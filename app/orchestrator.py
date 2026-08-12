"""Orchestrator — PULL-ON-DEMAND + pipeline gắp/đặt/verify (Mô hình B, cam cố định trên khay).

Rảnh (tay+cam free) → kéo ĐÚNG 1 job từ BE → bind khay → từng món: gắp → đặt → VERIFY DIFFERENTIAL
(chỉ chấp khi xuất hiện ĐÚNG 1 mã MỚI == đúng món) → AUDIT toàn khay → xong.
Lỗi 1 món: retry PICK_RETRY_MAX lần → GIỮ-STAFF (không fail cả đơn vô cớ).
"""
from __future__ import annotations
import asyncio
import logging
from collections import Counter
from app.config import settings
from app.schemas import ServingJob, StatusUpdate, JobState
from app.robot.fleet import fleet
from app.vision.qr_scanner import (snapshot, snapshot_dishes, dishes_of, check_tray,
                                   verify_new_placement, read_tray_code)

log = logging.getLogger("orchestrator")


class StationError(RuntimeError):
    """Lỗi gắn TRẠM (S1/S2/S3) + MÓN → BE ghi RobotEventLog đúng tay + đúng món."""
    def __init__(self, message: str, station: str | None = None, dish_id: str | None = None):
        super().__init__(message)
        self.station = station
        self.dish_id = dish_id


class HoldForStaff(StationError):
    """Retry hết vẫn không xong 1 món (verify sai / gắp hụt / mã không đọc / khay chưa tới)
    → GIỮ cho staff can thiệp (KHÔNG fail cả đơn)."""


class Orchestrator:
    def __init__(self):
        # queue CHỈ cho /order test + ReceiveJob push (dev). Luồng chính = pull-on-demand từ BE.
        self.queue: asyncio.Queue[ServingJob] = asyncio.Queue()
        self._wake = asyncio.Event()       # ping/idle-poll/startup set → thử kéo nếu đang rảnh
        self._report = None                # callback báo BE (gắn từ signalr)

    def set_reporter(self, report_cb) -> None:
        self._report = report_cb

    def notify_work_available(self) -> None:
        """Ping 'JobAvailable' / idle-poll / startup gọi → đánh thức run loop."""
        self._wake.set()

    async def submit(self, job: ServingJob) -> None:
        """DEV: /order test hoặc ReceiveJob push → hàng đợi local (hiếm dùng)."""
        await self.queue.put(job)
        self._wake.set()

    async def run(self) -> None:
        """PULL-ON-DEMAND: chờ đánh thức → xử job dev (nếu có) → kéo 1 job/lần từ BE tới khi hết."""
        log.info("job loop (pull-on-demand) bắt đầu")
        self._wake.set()                   # thử kéo ngay lúc khởi động (có job chờ sẵn)
        while True:
            await self._wake.wait()
            self._wake.clear()
            # 1) job dev đẩy vào queue local
            while not self.queue.empty():
                await self._safe_process(self.queue.get_nowait())
            # 2) PULL-ON-DEMAND: kéo 1 → xử XONG → mới kéo tiếp, tới khi BE trả 204
            from app.puller import pull_one_job
            while True:
                job = await asyncio.to_thread(pull_one_job)
                if job is None:
                    break
                await self._safe_process(job)

    async def _safe_process(self, job: ServingJob) -> None:
        try:
            await self._process(job)
        except HoldForStaff as e:
            log.warning("🧑‍🍳 GIỮ-STAFF %s: %s", job.orderId, e)
            await self._emit(job, JobState.FAILED, message=f"[GIỮ-STAFF] {e}",
                             station=e.station, dishId=e.dish_id)
        except Exception as e:  # noqa: BLE001
            log.exception("lỗi xử lý %s: %s", job.orderId, e)
            station = getattr(e, "station", None)
            dish_id = getattr(e, "dish_id", None)
            await self._emit(job, JobState.FAILED, message=str(e), station=station, dishId=dish_id)

    async def _process(self, job: ServingJob) -> None:
        log.info("▶️ xử lý %s (demo=%s)", job.orderId, settings.FIRST_TEST_DEMO_MOVE)
        await self._emit(job, JobState.DISPATCHED)

        # ===== TEST ĐẦU: 1 cú move an toàn chứng minh BE→robot =====
        # Chạy TRƯỚC bind khay → demo KHÔNG cần khay/camera (robot thật + Unity song song,
        # gạt gripper/cam). Vào luồng thật (FIRST_TEST_DEMO_MOVE=false) mới bind khay + verify.
        if settings.FIRST_TEST_DEMO_MOVE:
            await self._demo(job)
            return

        # ===== KHAY (Option B): job mới chưa có khay → chờ + quét mã khay vật lý → bind =====
        if not job.trayId:
            await self._bind_physical_tray(job)

        # ===== LUỒNG THẬT: gắp từng món + verify differential =====
        served = 0
        for slot_idx, item in enumerate(job.items, start=1):
            if item.done:
                log.info("   ⏭️ bỏ qua %s (đã phục vụ lượt trước)", item.dish)
                served += 1
                continue
            await self._serve_item(job, item, slot_idx)
            served += 1

        # ===== AUDIT toàn khay: mã món trên khay ⊆ đơn (bắt chén lạ/dư ca 2,3) =====
        await asyncio.to_thread(self._audit_tray, job)
        log.info("✅ %s xong (tray %s) — %d/%d món", job.orderId, job.trayId, served, len(job.items))

    async def _serve_item(self, job: ServingJob, item, slot_idx: int) -> None:
        station = item.station or settings.DEMO_STATION
        arm = fleet.get(station)
        if arm is None:
            raise HoldForStaff(f"không có cánh tay cho trạm {station}", station, item.dishId)
        lane_point = item.laneCode or f"{station}_L1"
        place_point = item.placeCode or f"PLACE_{station}_{slot_idx}"
        expected = item.expected_code
        last = ""
        # 1 lần chính + PICK_RETRY_MAX lần thử lại
        for attempt in range(1, settings.PICK_RETRY_MAX + 2):
            tag = "" if attempt == 1 else f" (retry {attempt - 1}/{settings.PICK_RETRY_MAX})"
            log.info("   → %s: gắp %s @%s → đặt @%s%s", station, item.dish, lane_point, place_point, tag)
            # MỐC TRƯỚC: mã món đang có trên khay (tay robot đang clear) — nền cho differential
            before = await asyncio.to_thread(snapshot_dishes, station)
            await self._emit(job, JobState.PICK_STARTED, station=station, dishId=item.dishId)
            ok = await asyncio.to_thread(arm.pick_and_place, item.dish, lane_point, place_point)
            if not ok:
                last = "pick_and_place thất bại"
                log.warning("   ⚠️ %s%s", last, tag)
                continue
            await self._emit(job, JobState.PICK_COMPLETED, station=station, dishId=item.dishId)
            # VERIFY: sau khi đặt, khay phải có ĐÚNG 1 mã MỚI == expected
            # (kèm kiểm KHAY vẫn đúng khay đã bind — khoan dung khi mã khay bị che)
            ok2, reason = await asyncio.to_thread(
                verify_new_placement, station, before, expected, job.trayCode)
            if ok2:
                await self._emit(job, JobState.PLACE_COMPLETED, station=station, dishId=item.dishId)
                return
            last = reason
            log.warning("   ⚠️ verify fail%s: %s", tag, reason)
        raise HoldForStaff(f"{item.dish}: {last} — giữ cho staff (gỡ chén sai khỏi khay nếu có)",
                           station, item.dishId)

    def _audit_tray(self, job: ServingJob) -> None:
        """Kiểm tra cuối (chế độ NGHIÊM — tay đã rút, khay đứng yên, không còn lý do 'bị che tạm'):
        ① PHẢI NHÌN THẤY đúng mã khay đã bind (bắt khay bị rút/tráo khay-không-mã — lỗ hổng 12/08)
        ② mã món trên khay không VƯỢT đơn (chén lạ/dư)
        ③ mã món trên khay không THIẾU so với đơn (bắt tô đã đặt bị nhấc mất giữa chừng)."""
        if not settings.QR_VERIFY_ENABLED:
            return
        snap = snapshot(settings.DEMO_STATION)
        ok_tray, why = check_tray(snap, job.trayCode, strict=True)   # chốt chặn cuối: PHẢI thấy đúng khay
        if not ok_tray:
            raise HoldForStaff(why, settings.DEMO_STATION)
        on_tray = dishes_of(snap)
        allowed: Counter = Counter()
        for it in job.items:
            allowed[it.expected_code] += it.quantity
        stray = on_tray - allowed          # mã trên khay vượt đơn = chén lạ/dư
        if stray:
            raise HoldForStaff(
                f"khay có chén LẠ/DƯ {dict(stray)} (đơn cần {dict(allowed)}) — staff kiểm",
                settings.DEMO_STATION)
        missing = allowed - on_tray        # đơn cần mà khay KHÔNG thấy = tô bị nhấc/lật/mã bị che
        if missing:
            raise HoldForStaff(
                f"khay THIẾU món {dict(missing)} (đơn cần {dict(allowed)}, khay thấy {dict(on_tray)}) "
                f"— tô bị nhấc mất/lật úp mã? staff kiểm",
                settings.DEMO_STATION)
        log.info("   🔎 audit khay OK: %s == đơn %s (khay %s xác nhận)",
                 dict(on_tray), dict(allowed), job.trayCode)

    async def _demo(self, job: ServingJob) -> None:
        arm = fleet.get(settings.DEMO_STATION)
        if arm is None:
            raise StationError(f"không có cánh tay {settings.DEMO_STATION} để demo", settings.DEMO_STATION)
        await self._emit(job, JobState.PICK_STARTED, station=settings.DEMO_STATION)
        log.info("   → demo_safe_move trên %s ...", settings.DEMO_STATION)
        ok = await asyncio.to_thread(arm.demo_safe_move)
        if not ok:
            raise StationError("demo_safe_move thất bại", settings.DEMO_STATION)
        await self._emit(job, JobState.DONE, station=settings.DEMO_STATION)
        log.info("✅ DEMO %s xong — BE bắn được xuống robot.", job.orderId)

    async def _bind_physical_tray(self, job: ServingJob) -> None:
        """Chờ + quét mã khay vật lý → bind vào job. Không thấy khay / bind lỗi → GIỮ-STAFF."""
        tray_code = await asyncio.to_thread(read_tray_code, settings.DEMO_STATION)
        if not tray_code:
            raise HoldForStaff("không thấy đúng 1 khay trước cam (hết giờ chờ) — giữ cho staff",
                               settings.DEMO_STATION)
        from app.puller import bind_tray                 # lazy: tránh vòng import
        tray_id = await asyncio.to_thread(bind_tray, job.jobId, tray_code)
        if not tray_id:
            raise HoldForStaff(f"bind khay '{tray_code}' thất bại (khay bận/không tồn tại?)",
                               settings.DEMO_STATION)
        job.trayId = tray_id
        job.trayCode = tray_code          # NHỚ mã khay → verify/audit đối chiếu suốt lúc ráp
        log.info("   🗄️ bind khay %s (%s) vào %s", tray_code, tray_id, job.orderId)

    async def _emit(self, job: ServingJob, state: JobState, **kw) -> None:
        if self._report:
            await self._report(StatusUpdate(
                orderId=job.orderId, trayId=job.trayId, state=state.value, **kw))


orchestrator = Orchestrator()
