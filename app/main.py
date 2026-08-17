"""FastAPI app — khởi động fleet + job loop + SignalR; cung cấp endpoint test/giám sát."""
from __future__ import annotations
import asyncio
import logging
import unicodedata
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.config import settings
from app.schemas import ServingJob
from app.robot.fleet import fleet
from app.orchestrator import orchestrator
from app.signalr.client import signalr_client

# Ghi log ra CẢ terminal lẫn service.log (append) — để soi lại sau demo / Claude đọc trực tiếp.
# (Access log "POST /arm/play... 200" là của uvicorn, vẫn chỉ ra terminal — app log mới vào file.)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(),
              logging.FileHandler("service.log", encoding="utf-8")],
)
log = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Khởi động robot-arm-service (DRY_RUN=%s)", settings.DRY_RUN)
    fleet.connect_all()

    # HÂM NÓNG camera ngay lúc boot (nền): mở MSMF + warmup mất ~15-20s — không hâm thì
    # cú /scan-tray ĐẦU TIÊN timeout, Unity tray-first tưởng lỗi (đo 13/08: lần 1 15s, sau đó 1.3s).
    if settings.QR_VERIFY_ENABLED:
        def _warm_cam() -> None:
            from app.vision.camera import get_camera
            ok = get_camera().open()
            log.info("Hâm nóng camera lúc boot: %s", "OK" if ok else "KHÔNG MỞ ĐƯỢC")
        asyncio.get_running_loop().run_in_executor(None, _warm_cam)

    loop_task = asyncio.create_task(orchestrator.run())   # job loop chạy nền
    await signalr_client.start()                          # nối RA Backend (ping/status)

    # PULL-ON-DEMAND: lưới an toàn idle-poll đánh thức orchestrator (nó tự kéo 1 job/lần khi rảnh).
    # orchestrator.run() đã tự thử kéo lúc khởi động (job chờ sẵn).
    from app.puller import idle_poll_loop
    poll_task = asyncio.create_task(idle_poll_loop())

    # Nhịp tim: báo BE các trạm còn sống (LastHeartbeatUtc + Offline->Idle), 20s/lần.
    # CHỈ beat trạm có kết nối robot thật (DRY_RUN: mock luôn connected) — trạm đứt dây
    # thì ngừng beat, BE/watchdog mới biết nó chết thật.
    async def heartbeat_loop() -> None:
        await asyncio.sleep(5)          # chờ SignalR mở kết nối (tránh bắn trước on_open)
        while True:
            stations = [s for s, arm in fleet.arms.items() if arm.connected]
            if stations:
                await signalr_client.heartbeat(stations)
            await asyncio.sleep(20)

    hb_task = asyncio.create_task(heartbeat_loop())

    yield
    loop_task.cancel()
    poll_task.cancel()
    hb_task.cancel()


app = FastAPI(title="Smart Canteen — robot-arm-service", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"ok": True, "dry_run": settings.DRY_RUN}


@app.get("/state")
def state():
    return {"arms": fleet.states(), "queue": orchestrator.queue.qsize()}


@app.post("/order")
async def order(job: ServingJob):
    """Endpoint TEST (thay SignalR khi dev local) — đẩy 1 ServingJob vào hàng đợi."""
    await orchestrator.submit(job)
    return {"status": "accepted", "orderId": job.orderId, "tray": job.trayCode or job.trayId}


# ============================================================================
# DEMO HỘI ĐỒNG — Unity = thuyền trưởng, Edge = "hộp thiết bị" (tay thật + webcam).
# Unity gọi 3 endpoint dưới; Edge KHÔNG pull/claim job (Unity lo hết phần BE).
#   POST /arm/play/{station}  -> tay THẬT diễn script cài sẵn của trạm (con rối, song song animate)
#   GET  /scan-tray           -> Unity MƯỢN webcam đọc mã KHAY (rồi Unity bind qua BE để validate)
#   POST /verify              -> Unity MƯỢN webcam kiểm mã MÓN `expected` có trên khay không
# ============================================================================

# Kịch bản diễn theo LANE THẬT trên kệ (1 tay/1 kệ 3 lane). Key = "L1".."L3".
# Endpoint nhận cả laneCode đầy đủ ("S1_L2", "S2_L1" -> lấy SỐ lane) lẫn tên cũ ("S2" -> "L2").
# PLACE_* đã DẠY LẠI với gripper (flange cao ~16-18cm, canh đầu gripper ở cao độ khay) -> an toàn.
ARM_SCRIPTS: dict[str, list[str]] = {
    "L1": ["HOME", "S1_L1", "PLACE_S1_1", "HOME"],
    "L2": ["HOME", "S1_L2", "PLACE_S1_2", "HOME"],
    "L3": ["HOME", "S1_L3", "PLACE_S1_3", "HOME"],
}


def _lane_key(raw: str) -> str:
    """Chuẩn hoá tham số play -> key lane thật: 'S1_L2'/'s2_l1' -> 'L2'/'L1';
    tên cũ 'S2' -> 'L2' (tương thích curl/test cũ); 'L2' giữ nguyên."""
    key = (raw or "").strip().upper()
    if "_L" in key:
        return "L" + key.split("_L", 1)[1]
    if len(key) == 2 and key[0] == "S" and key[1].isdigit():
        return "L" + key[1]
    return key
_arm_busy = asyncio.Lock()


@app.post("/arm/play/{station}")
async def arm_play(station: str, vel: float = 50.0, ovl: float = 60.0):
    """Tay THẬT diễn kịch bản 1 LANE — Unity gọi đúng lúc twin PickStarted lane đó.
    Nhận laneCode đầy đủ ("S1_L2") hoặc tên cũ ("S2") — xem _lane_key.
    KHÔNG pull, KHÔNG claim job. Chỉ phát lại chuỗi teaching point.
    Tốc độ mặc định vel=50/ovl=60 (chốt 8/11 sau khi chạy thử an toàn ở 15/30);
    override từng lần gọi bằng query ?vel=&ovl= nếu cần chậm lại/nhanh hơn."""
    lane = _lane_key(station)
    seq = ARM_SCRIPTS.get(lane)
    if not seq:
        return JSONResponse(status_code=400, content={
            "ok": False, "error": f"Không có script cho lane '{station}' (key '{lane}'). Có: {list(ARM_SCRIPTS)}"})

    from app.robot.teaching import load_points
    pts = load_points()
    missing = [n for n in dict.fromkeys(seq) if n not in pts]
    if missing:
        return JSONResponse(status_code=409, content={
            "ok": False, "error": f"Thiếu teaching point (dạy lại với gripper trước): {missing}"})

    arm = fleet.get(settings.DEMO_STATION)
    if arm is None or not (arm.connected or await asyncio.to_thread(arm.connect)):
        return JSONResponse(status_code=503, content={"ok": False, "error": "Chưa kết nối robot thật."})

    # B2 fix: tay bận thì XẾP HÀNG chờ tới lượt (asyncio.Lock FIFO) — KHÔNG 409-drop.
    # Mỗi lượt ~7s (vel 50) nên chờ ngắn; Unity timeout 180s là trần an toàn phía gọi.
    if _arm_busy.locked():
        log.info("lane %s: tay đang bận → xếp hàng chờ tới lượt", lane)
    async with _arm_busy:
        if settings.ARM_PLAY_GRIP:
            # GĐ4 — GẮP THẬT: wake -> HOME (MoveJ) -> pick_and_place (tcp, hạ/nhấc THẲNG
            # đứng + đóng/mở kẹp JODELL) -> HOME. seq = [HOME, lane, place, HOME].
            def _grip_play() -> bool:
                if arm.dry_run:
                    log.info("(dry) grip play %s", seq)
                    return True
                arm.wake()
                if not arm.move_to_point("HOME", vel, ovl):
                    return False
                if not arm.pick_and_place(lane, seq[1], seq[2], vel, ovl):
                    return False
                return arm.move_to_point("HOME", vel, ovl)
            ok = await asyncio.to_thread(_grip_play)
        else:
            ok = await asyncio.to_thread(arm.run_sequence, seq, vel, ovl)
    return {"ok": bool(ok), "lane": lane, "requested": station,
            "sequence": seq, "grip": settings.ARM_PLAY_GRIP}


@app.get("/scan-tray")
async def scan_tray(station: str | None = None, wait: float | None = None):
    """Unity MƯỢN webcam Edge đọc mã KHAY vật lý -> trả CHUỖI thô.
    Unity cầm mã này hỏi BE CheckTray (hợp lệ?) rồi mới pull + bind.
    wait=0 -> QUÉT NHANH 1 lần (vòng poll tray-first, không chặn 30s); bỏ trống -> chờ TRAY_WAIT_SEC."""
    from app.vision.qr_scanner import read_tray_code
    st = station or settings.DEMO_STATION
    code = await asyncio.to_thread(read_tray_code, st, wait)
    return {"station": st, "trayCode": code or None, "found": bool(code)}


class VerifyBody(BaseModel):
    expected: str                 # mã món BE gửi khi Unity pull job
    station: str | None = None
    wait: float | None = None     # >0: chờ mã xuất hiện tới ngần này giây (demo không arm —
                                  #     NGƯỜI đặt tô cần thời gian; thấy mã là trả NGAY, không chờ đủ)


@app.post("/verify")
async def verify(body: VerifyBody):
    """Unity MƯỢN webcam Edge kiểm mã món `expected` có XUẤT HIỆN trên khay không.
    wait bỏ trống/0 = chụp MỘT phát (luồng arm thật — tô đã nằm sẵn trên khay).
    wait > 0 = chụp lặp tới khi thấy mã hoặc hết giờ (demo không arm: người đặt tô tay).
    Trả ok + danh sách mã thấy được (Unity/BE quyết định xử lý tiếp)."""
    from app.vision.qr_scanner import snapshot, dishes_of
    st = body.station or settings.DEMO_STATION

    # So khớp KHÔNG phân biệt hoa/thường + chuẩn hoá Unicode (NFC) — giống check_tray dùng .upper().
    # Chén in mã "Cơm Trắng" nhưng tên món trong đơn là "Cơm trắng" -> vẫn phải khớp.
    def _norm(s: str) -> str:
        return unicodedata.normalize("NFC", s or "").strip().casefold()

    exp = _norm(body.expected)
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    deadline = t0 + max(0.0, float(body.wait or 0.0))
    seen_all: set[str] = set()
    while True:
        snap = await asyncio.to_thread(snapshot, st)
        seen = list(dishes_of(snap).keys())
        seen_all.update(seen)
        ok = any(_norm(s) == exp for s in seen)
        now = loop.time()
        if ok or now >= deadline:
            return {"station": st, "expected": body.expected, "ok": ok, "seen": seen,
                    "seenDuringWait": sorted(seen_all), "waited": round(now - t0, 1)}
        await asyncio.sleep(0.4)   # nhường event loop giữa 2 cú chụp (mỗi cú đã tốn ~1-4s decode)


@app.get("/camera/stream")
async def camera_stream(request: Request, index: int | None = None, seconds: float = 300.0):
    """XEM WEBCAM trực tiếp trong trình duyệt (debug) — vẽ khung + in mã decode được.

    Dùng CHUNG Camera singleton với job loop → KHÔNG tranh cổng USB (khác scan_dotcode.py).
    Giới hạn ~6 fps cho nhẹ, tránh giành khung với lúc verify.

    `index` = chọn camera để DÒ (không truyền → dùng CAM_INTAKE_INDEX trong .env):
      http://localhost:8000/camera/stream          (cam đang cấu hình)
      http://localhost:8000/camera/stream?index=1  (thử cam khác)
    Tìm được cam đúng rồi thì set CAM_INTAKE_INDEX trong .env cho khớp.
    """
    import asyncio
    import time
    import cv2
    from fastapi.responses import StreamingResponse
    from app.vision.camera import get_camera
    from app.vision.codes import detect

    def _render(frame) -> bytes | None:
        for payload, pts in detect(frame):
            p = pts.reshape(-1, 1, 2)
            cv2.polylines(frame, [p], True, (0, 255, 0), 2)
            x, y = int(pts[:, 0].min()), int(pts[:, 1].min())
            # OpenCV không vẽ được dấu tiếng Việt → tên món có dấu sẽ hiện '?' (chỉ là hiển thị)
            cv2.putText(frame, payload, (x, max(20, y - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        ok, buf = cv2.imencode(".jpg", frame)
        return buf.tobytes() if ok else None

    async def gen():
        # PHẢI thoát được: tab đóng -> is_disconnected; và luôn có hạn `seconds`
        # (nếu không, uvicorn reload/Ctrl+C sẽ treo ở "Waiting for connections to close").
        cam = get_camera(index)
        deadline = time.monotonic() + max(1.0, seconds)
        try:
            while time.monotonic() < deadline:
                if await request.is_disconnected():
                    break
                frame = await asyncio.to_thread(cam.grab)      # không chặn event loop
                if frame is not None:
                    jpg = await asyncio.to_thread(_render, frame)
                    if jpg:
                        yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
                await asyncio.sleep(0.15)
        finally:
            # DÒ index (?index=...) xong thì TRẢ device lại — giữ mở nhiều index (kể cả index ẢO)
            # sẽ làm cam thật báo "can't grab frame". Cam đang cấu hình thì giữ cho job loop.
            if index is not None and index != settings.CAM_INTAKE_INDEX:
                from app.vision.camera import release_camera
                await asyncio.to_thread(release_camera, index)

    return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=f")
