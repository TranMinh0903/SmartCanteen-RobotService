"""VISION — Mô hình B: cam CỐ ĐỊNH top-down nhìn xuống khay.

1 khung thấy NHIỀU mã (mã khay + mã chén các món đã đặt). Vì vậy:
  - "ảnh chụp" (snapshot) = đọc NHIỀU khung, chỉ tin mã xuất hiện ĐỦ số khung (chống lóa/chập chờn),
    ĐẾM theo vị trí (2 chén cùng món = 2).
  - đọc mã khay: lọc theo TRAY_CODE_PREFIX, phải đúng 1 khay (ca "2 mã khay").
  - verify đặt món: so DIFFERENTIAL — chỉ chấp khi có ĐÚNG 1 mã MỚI == đúng món
    (mã có sẵn từ trước / mã khay / món khác đều không đánh lừa được).

Webcam bật/tắt bằng QR_VERIFY_ENABLED (ĐỘC LẬP với DRY_RUN của robot).
"""
from __future__ import annotations
import logging
import time
from collections import Counter
from app.config import settings

log = logging.getLogger("qr")


# ---------- ảnh chụp đồng thuận ----------
def snapshot(station: str) -> Counter:
    """Đọc CONSENSUS_FRAMES khung → Counter mã ỔN ĐỊNH (median số lượng qua các khung).

    Gồm CẢ mã khay lẫn mã món. Dùng median để 1 khung lóa/miss không làm sai kết quả.
    """
    from app.vision.camera import get_camera
    from app.vision.codes import read_multiset
    cam = get_camera()
    frames: list[Counter] = []
    deadline = time.monotonic() + settings.SNAPSHOT_TIMEOUT_SEC
    while len(frames) < settings.CONSENSUS_FRAMES and time.monotonic() < deadline:
        frame = cam.grab()
        if frame is None:
            time.sleep(0.05)
            continue
        frames.append(read_multiset(frame))
        time.sleep(0.03)
    if not frames:
        return Counter()
    payloads = set().union(*(set(c) for c in frames))
    result: Counter = Counter()
    for p in payloads:
        counts = sorted(c.get(p, 0) for c in frames)
        med = counts[len(counts) // 2]        # median: mã phải thấy ở ĐA SỐ khung mới tính
        if med > 0:
            result[p] = med
    return result


def _is_tray(code: str) -> bool:
    return bool(code) and code.upper().startswith(settings.TRAY_CODE_PREFIX.upper())


def _dishes(counter: Counter) -> Counter:
    """Bỏ mã khay → chỉ còn mã MÓN."""
    return Counter({c: n for c, n in counter.items() if not _is_tray(c)})


def dishes_of(counter: Counter) -> Counter:
    """Phần mã MÓN của 1 ảnh chụp (public — orchestrator dùng cho audit)."""
    return _dishes(counter)


def check_tray(counter: Counter, expected_code: str | None, strict: bool = False) -> tuple[bool, str]:
    """Giữ đúng khay đã bind trong suốt lúc ráp.

    KHOAN DUNG (mặc định — giữa lúc ráp, tay/tô che là chuyện thường):
    - Không thấy mã khay nào  → OK.
    NGHIÊM (strict=True — dùng ở AUDIT CUỐI, tay đã rút, khay đứng yên):
    - Không thấy mã khay đã bind → FAIL: khay bị rút/tráo bằng khay không mã, hoặc nhãn khay
      bị tô che (nhãn phải dán góc/mép khay — vị trí không bao giờ bị che khi khay đầy).
    Chung cho cả 2 chế độ:
    - Thấy mã khay và CÓ khay đã bind → OK (thấy thêm khay khác thì chỉ cảnh báo).
    - Thấy mã khay nhưng KHÔNG có khay đã bind → SAI KHAY (bị tráo/rút) → caller giữ-staff.
    """
    if not expected_code:
        return True, ""                       # job chạy không khay → không có gì để đối chiếu
    trays = [c for c in counter if _is_tray(c)]
    if not trays:
        if strict:
            return False, (f"AUDIT: không thấy mã khay nào để xác nhận khay {expected_code!r} — "
                           f"khay bị rút/tráo hoặc nhãn bị che (nhãn khay phải dán mép, không bị tô đè)")
        return True, ""                       # bị che → khoan dung
    if any(c.upper() == expected_code.upper() for c in trays):
        if len(trays) > 1:
            log.warning("thấy NHIỀU khay %s (khay đã bind %r vẫn có mặt)", trays, expected_code)
        return True, ""
    return False, (f"SAI KHAY: khung thấy {trays} nhưng đơn gắn với {expected_code!r} "
                   f"(khay bị tráo/rút giữa chừng?)")


def snapshot_dishes(station: str) -> Counter:
    """Ảnh chụp CHỈ mã món trên khay (bỏ mã khay). Dùng làm mốc 'trước' cho differential."""
    if not settings.QR_VERIFY_ENABLED:
        return Counter()
    return _dishes(snapshot(station))


# ---------- đọc mã KHAY (bind-tray) ----------
def read_tray_code(station: str, wait_sec: float | None = None) -> str:
    """Chờ đúng 1 mã KHAY (prefix TRAY_CODE_PREFIX) xuất hiện trước cam → trả mã đó.

    QR_VERIFY_ENABLED=false → trả settings.MOCK_TRAY_CODE.
    0 khay → chờ tới ngân sách (khay chưa tới); >1 khay → mập mờ, không đoán bừa.
    Hết giờ / mập mờ → trả "" (caller xử: giữ-staff / chờ tiếp).

    wait_sec: None → dùng TRAY_WAIT_SEC (mặc định, cho bind); 0 → QUÉT NHANH 1 lần
      (cho vòng poll tray-first của Unity — không chặn 30s mỗi nhịp idle).
    """
    if not settings.QR_VERIFY_ENABLED:
        code = settings.MOCK_TRAY_CODE
        log.info("[%s] (mock) mã khay = %r", station, code)
        return code
    budget = settings.TRAY_WAIT_SEC if wait_sec is None else max(0.0, wait_sec)
    deadline = time.monotonic() + budget
    while True:
        trays = [c for c in snapshot(station) if _is_tray(c)]
        if len(trays) == 1:
            log.info("[%s] 📷 mã khay = %r", station, trays[0])
            return trays[0]
        if len(trays) > 1:
            log.warning("[%s] 📷 THẤY %d mã khay %s — mập mờ, không bind bừa", station, len(trays), trays)
        if time.monotonic() >= deadline:
            if budget > 0:                    # quét nhanh (budget=0) thì im lặng, khỏi spam log mỗi giây
                log.warning("[%s] 📷 hết %.0fs chưa thấy đúng 1 mã khay (thấy %s)",
                            station, budget, trays or "∅")
            return ""
        time.sleep(0.15)


# ---------- verify ĐẶT MÓN (differential) ----------
def verify_new_placement(station: str, before: Counter, expected: str,
                         tray_code: str | None = None) -> tuple[bool, str]:
    """True nếu SAU khi đặt, trên khay xuất hiện ĐÚNG 1 mã MỚI == `expected` (so với `before`).

    - Chưa thấy gì mới (robot đang che / mã chưa đọc được / DRY chờ người đưa mã) → chờ tới PLACE_VERIFY_SEC.
    - Có mã mới nhưng SAI món / nhiều hơn 1 → FAIL dứt khoát (không chờ nữa).
    Trả (ok, lý do) để caller ghi log + quyết định retry/giữ-staff.
    """
    if not settings.QR_VERIFY_ENABLED:
        return True, f"(mock) {expected}"
    deadline = time.monotonic() + settings.PLACE_VERIFY_SEC
    last_new: Counter = Counter()
    while True:
        snap = snapshot(station)             # 1 ảnh chụp dùng cho CẢ kiểm khay lẫn kiểm món
        ok_tray, why = check_tray(snap, tray_code)
        if not ok_tray:                      # khay bị tráo giữa chừng → dừng ngay, đừng đặt tiếp
            return False, why
        after = _dishes(snap)
        new = after - before                 # Counter trừ: chỉ giữ cái TĂNG (mã mới xuất hiện)
        last_new = new
        total = sum(new.values())
        if total == 1 and new.get(expected, 0) == 1:
            log.info("[%s] 📷 verify OK: mã mới = %r", station, expected)
            return True, f"đúng {expected}"
        if total >= 1:                        # có mã mới nhưng SAI / >1 → fail ngay
            return False, f"đặt SAI: mã mới={dict(new)} (cần {{{expected!r}:1}})"
        if time.monotonic() >= deadline:
            return False, (f"hết {settings.PLACE_VERIFY_SEC:.0f}s không thấy mã mới đúng {expected!r} "
                           f"(chưa đặt / mã không đọc được)")
        time.sleep(0.1)
