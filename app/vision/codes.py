"""Đọc mã trên nắp hộp từ 1 khung — hỗ trợ QR (OpenCV) + Data Matrix (pylibdmtx).

- QR: cv2.QRCodeDetector (sẵn, nhanh).
- Data Matrix: pylibdmtx (cài thêm; cần setuptools<74 trên Python 3.12). Optional —
  thiếu lib thì tự bỏ qua, QR vẫn chạy.
- Chọn loại đọc qua settings.CODE_KIND = qr | datamatrix | both.

Mỗi mã trả (payload, points) với points = 4 điểm góc (để vẽ overlay).
"""
from __future__ import annotations
import logging
import numpy as np
import cv2
from app.config import settings

log = logging.getLogger("codes")
_qr = cv2.QRCodeDetector()

# --- Data Matrix (optional) ---
try:
    from pylibdmtx.pylibdmtx import decode as _dm_decode, encode as _dm_encode
    _HAS_DM = True
except Exception as e:  # noqa: BLE001
    _HAS_DM = False
    _dm_decode = _dm_encode = None
    log.info("pylibdmtx chưa sẵn sàng (%s) → chỉ đọc QR. Cài: pip install pylibdmtx \"setuptools<74\"", e)


def _kind() -> str:
    return (settings.CODE_KIND or "both").lower()


def _detect_qr(frame):
    out = []
    try:
        ok, decoded, points, _ = _qr.detectAndDecodeMulti(frame)
        if ok and points is not None:
            for i, data in enumerate(decoded):
                if data:
                    out.append((data, points[i].astype(int)))
    except cv2.error:
        pass
    if not out:
        try:
            data, points, _ = _qr.detectAndDecode(frame)
            if data and points is not None:
                out.append((data, points.reshape(-1, 2).astype(int)))
        except cv2.error:
            pass
    return out


# pylibdmtx KHÔNG chịu được 2 decode song song (stream + scan/verify cùng lúc → chia nhau CPU
# trong ngân sách wall-clock → CẢ HAI trắng tay trước hạn — đo 13/08: battery 0/30 khi tab
# stream đang mở). Khóa toàn cục: một decode một thời điểm, ai tới sau xếp hàng giữ trọn ngân sách.
_DM_LOCK = __import__("threading").Lock()
# Khung ≥ ngưỡng này decode trên BẢN THU 0.5 (vùng tìm giảm 4× → nhanh hơn hẳn; mã in 4-5cm
# ở cự ly làm việc vẫn thừa nét — đo 13/08: thu 0.5 + 600ms = 3/3 mã mọi khung).
_DM_DOWNSCALE_W = 1400


def _detect_dm(frame):
    if not _HAS_DM:
        return []
    scale = 0.5 if frame.shape[1] >= _DM_DOWNSCALE_W else 1.0
    work = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale != 1.0 else frame
    h = work.shape[0]
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    out = []
    try:
        with _DM_LOCK:
            found = _dm_decode(gray, timeout=settings.CODE_DM_TIMEOUT_MS, max_count=8)
        inv = 1.0 / scale
        for d in found:
            payload = d.data.decode("utf-8", "ignore")
            left, top, w, hh = d.rect.left, d.rect.top, d.rect.width, d.rect.height
            # pylibdmtx gốc toạ độ Ở DƯỚI-trái → lật y cho cv2 (gốc trên-trái); toạ độ theo
            # ẢNH LÀM VIỆC (đã thu) → nhân ngược inv để trả về hệ khung GỐC.
            y2 = h - top
            y1 = h - (top + hh)
            pts = (np.array([[left, y1], [left + w, y1], [left + w, y2], [left, y2]], dtype=float)
                   * inv).astype(int)
            out.append((payload, pts))
    except Exception as e:  # noqa: BLE001
        log.debug("DM decode lỗi: %s", e)
    return out


def detect(frame):
    """Trả [(payload, points)] cho mọi mã thấy trong khung (QR và/hoặc Data Matrix)."""
    if frame is None:
        return []
    kind = _kind()
    results = []
    if kind in ("qr", "both"):
        results += _detect_qr(frame)
    if kind in ("datamatrix", "dm", "both"):
        results += _detect_dm(frame)
    # khử trùng theo payload
    seen, uniq = set(), []
    for payload, pts in results:
        if payload and payload not in seen:
            seen.add(payload)
            uniq.append((payload, pts))
    return uniq


def read_codes(frame) -> list[str]:
    return [p for p, _ in detect(frame)]


def read_one(frame) -> str | None:
    codes = read_codes(frame)
    return codes[0] if codes else None


# ===== Đọc theo VỊ TRÍ (đếm được 2 chén CÙNG món) =====
# detect() khử trùng theo payload → 2 chén "Com Ga" gộp thành 1, ĐẾM SAI. Ở đây KHÔNG khử trùng
# mà gom theo cụm vị trí: 2 mã cùng nội dung ở 2 chỗ = 2 chén; cùng chỗ (nhiễu) = 1.
_SAME_SPOT_PX = 40      # 2 tâm gần hơn ngần này coi là CÙNG 1 mã vật lý — CHUẨN THEO KHUNG 1280px


def _same_spot_px(frame) -> int:
    """Ngưỡng 'cùng chỗ' scale theo bề rộng khung — 40px căn ở 1280; lên 1080p/2K phải nở theo,
    không thì 2 chén sát nhau bị đếm sai (mìn #3 kế hoạch validate cam)."""
    return max(20, int(_SAME_SPOT_PX * frame.shape[1] / 1280))


def _center(pts) -> tuple[int, int]:
    import numpy as _np
    a = _np.asarray(pts).reshape(-1, 2)
    return int(a[:, 0].mean()), int(a[:, 1].mean())


def _detect_all(frame):
    """Như detect() nhưng KHÔNG khử trùng payload — trả [(payload, center)] cho MỌI mã vật lý."""
    if frame is None:
        return []
    kind = _kind()
    raw = []
    if kind in ("qr", "both"):
        raw += _detect_qr(frame)
    if kind in ("datamatrix", "dm", "both"):
        raw += _detect_dm(frame)
    out = []
    spot = _same_spot_px(frame)
    for payload, pts in raw:
        if not payload:
            continue
        c = _center(pts)
        # gộp nếu đã có mã CÙNG payload ở cụm gần (tránh đếm đôi 1 mã vật lý)
        dup = any(p == payload and abs(cx - c[0]) <= spot and abs(cy - c[1]) <= spot
                  for p, (cx, cy) in out)
        if not dup:
            out.append((payload, c))
    return out


def read_multiset(frame):
    """Counter payload→SỐ LƯỢNG (đếm theo vị trí). Frame None → Counter rỗng."""
    from collections import Counter
    return Counter(p for p, _ in _detect_all(frame))


def encode_datamatrix(text: str):
    """Sinh ảnh Data Matrix (BGR ndarray) cho `text`. None nếu không có pylibdmtx."""
    if not _HAS_DM:
        return None
    enc = _dm_encode(text.encode("utf-8"))
    return np.frombuffer(enc.pixels, dtype=np.uint8).reshape(enc.height, enc.width, 3)
