"""Nhận diện món bằng QUÉT DOTCODE/QR trên chén.

Luồng: robot GẮP theo teaching point → ĐẶT lên khay → gọi verify_dish() để camera
(top-down vùng khay) quét dotcode nắp và so với món kỳ vọng.
DRY_RUN / chưa gắn scanner → trả True (giả định đúng) để test logic.
"""
from __future__ import annotations
import logging
from app.config import settings

log = logging.getLogger("qr")


def read_tray_code(station: str) -> str:
    """Đọc MÃ KHAY vật lý ở vùng nạp (đầu quy trình) → dùng để bind-tray.

    DRY_RUN / chưa gắn scanner → trả settings.MOCK_TRAY_CODE (phải là Tray đã đăng ký trên BE).
    """
    if settings.DRY_RUN or not settings.QR_VERIFY_ENABLED:
        code = settings.MOCK_TRAY_CODE
        log.info("[%s] (dry) đọc mã khay = %r", station, code)
        return code
    code = _read_qr(station)          # camera vùng nạp decode QR/dotcode trên khay
    log.info("[%s] đọc mã khay = %r", station, code)
    return code


def verify_dish(station: str, expected: str) -> bool:
    """True nếu QR chén ở trạm `station` khớp món `expected`."""
    if settings.DRY_RUN or not settings.QR_VERIFY_ENABLED:
        log.info("[%s] (dry) verify QR chén = %s → OK", station, expected)
        return True
    # TODO: đọc khung hình từ camera/scanner của trạm này, decode QR
    #   import cv2; det = cv2.QRCodeDetector(); data,_,_ = det.detectAndDecode(frame)
    #   return data == expected
    code = _read_qr(station)
    ok = (code == expected)
    if not ok:
        log.warning("[%s] QR chén SAI: đọc '%s', cần '%s'", station, code, expected)
    return ok


def _read_qr(station: str) -> str:
    """Chụp 1 khung từ camera của trạm rồi decode QR/dotcode nắp chén.

    Hiện 1 webcam (top-down) phục vụ chung → dùng CAM_INTAKE_INDEX cho mọi trạm.
    Khi đủ camera/trạm: map station → index riêng ở đây.
    """
    from app.vision.camera import get_camera
    from app.vision.codes import read_one
    frame = get_camera().grab()           # mặc định CAM_INTAKE_INDEX
    if frame is None:
        log.warning("[%s] không lấy được khung từ camera", station)
        return ""
    return read_one(frame) or ""
