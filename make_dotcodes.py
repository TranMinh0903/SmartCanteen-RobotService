"""Sinh ảnh mã (QR hoặc Data Matrix) để dán lên nắp hộp / chiếu vào webcam.

Chạy:
  .venv\\Scripts\\python make_dotcodes.py                  # QR, danh sách mặc định
  .venv\\Scripts\\python make_dotcodes.py CA_KHO COM CANH   # QR, tự chọn
  .venv\\Scripts\\python make_dotcodes.py --dm             # Data Matrix (mã chấm vuông)
  .venv\\Scripts\\python make_dotcodes.py --dm CA_KHO COM   # Data Matrix, tự chọn
  .venv\\Scripts\\python make_dotcodes.py --dm --session ca.json   # DM theo SESSION THẬT:
      đọc JSON GET /api/sessions/{id} (Tiến Hùng gửi) -> mỗi món 1 mã,
      NỘI DUNG = dishId (GUID — /verify so đúng cái này), NHÃN DƯỚI = TÊN MÓN
      (PIL + font Windows để có dấu tiếng Việt) + 1 tờ A4 gộp để in.

Ảnh lưu ./dotcodes/<qr|dm>/<TEN>.png — mỗi ảnh là 1 mã + chữ tên ở dưới.
Nội dung = ĐỊNH DANH MÓN (khớp với cái service verify/đếm).
"""
import json
import os
import re
import sys
import cv2
import numpy as np

DEFAULT = ["CA_KHO", "CA_CHIEN", "THIT_KHO", "THIT_CHIEN", "PHO", "HU_TIU", "COM_GA", "SALAD"]
SIZE = 480           # cạnh mã (px)
QUIET = 40           # viền trắng (quiet zone) — BẮT BUỘC để đọc được
LABEL_H = 70
VN_FONT = r"C:\Windows\Fonts\segoeui.ttf"   # có dấu tiếng Việt (fallback arial)


def base_code(text: str, kind: str):
    """Trả ảnh mã (BGR) chưa viền/nhãn."""
    if kind == "dm":
        from app.vision.codes import encode_datamatrix
        img = encode_datamatrix(text)
        if img is None:
            raise RuntimeError("pylibdmtx chưa cài. Chạy: pip install pylibdmtx \"setuptools<74\"")
        return cv2.resize(img, (SIZE, SIZE), interpolation=cv2.INTER_NEAREST)
    enc = cv2.QRCodeEncoder.create()
    qr = enc.encode(text)
    qr = cv2.resize(qr, (SIZE, SIZE), interpolation=cv2.INTER_NEAREST)
    return cv2.cvtColor(qr, cv2.COLOR_GRAY2BGR)


def _label_img(text: str, w: int) -> np.ndarray:
    """Nhãn chữ (BGR). Ưu tiên PIL + font Windows (tiếng Việt CÓ DẤU);
    thiếu PIL/font thì rớt về cv2 Hershey (mất dấu — chỉ dành mã ASCII)."""
    try:
        from PIL import Image, ImageDraw, ImageFont
        font_path = VN_FONT if os.path.exists(VN_FONT) else r"C:\Windows\Fonts\arial.ttf"
        font = ImageFont.truetype(font_path, 44)
        img = Image.new("RGB", (w, LABEL_H), "white")
        d = ImageDraw.Draw(img)
        tw = d.textlength(text, font=font)
        d.text(((w - tw) // 2, 8), text, fill="black", font=font)
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    except Exception:  # noqa: BLE001
        label = np.full((LABEL_H, w, 3), 255, np.uint8)
        cv2.putText(label, text, (QUIET, LABEL_H - 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
        return label


def make_one(content: str, kind: str, out_dir: str,
             label: str | None = None, filename: str | None = None):
    """content = chuỗi NẰM TRONG MÃ; label = chữ in dưới (mặc định = content)."""
    code = base_code(content, kind)
    code = cv2.copyMakeBorder(code, QUIET, QUIET, QUIET, QUIET,
                              cv2.BORDER_CONSTANT, value=(255, 255, 255))
    w = code.shape[1]
    img = np.vstack([code, _label_img(label or content, w)])
    safe = re.sub(r'[\\/:*?"<>| ]+', "_", filename or label or content)
    path = os.path.join(out_dir, f"{safe}.png")
    _imwrite_unicode(path, img)
    return path, img


def _imwrite_unicode(path: str, img: np.ndarray) -> None:
    """cv2.imwrite phá tên file có dấu trên Windows (ghi mojibake) -> encode rồi tự ghi bytes."""
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError(f"imencode fail: {path}")
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def make_sheet(tiles: list, out_path: str, cols: int = 3, pad: int = 60):
    """Ghép các ảnh mã thành 1 tờ để in (nền trắng, lưới cols cột)."""
    th = max(t.shape[0] for t in tiles)
    tw = max(t.shape[1] for t in tiles)
    rows = (len(tiles) + cols - 1) // cols
    sheet = np.full((rows * (th + pad) + pad, cols * (tw + pad) + pad, 3), 255, np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        y = pad + r * (th + pad)
        x = pad + c * (tw + pad)
        sheet[y:y + t.shape[0], x:x + t.shape[1]] = t
    _imwrite_unicode(out_path, sheet)
    return out_path


def gen_from_session(json_path: str, kind: str):
    """Đọc JSON session (GET /api/sessions/{id}) -> mã cho TỪNG MÓN:
    nội dung = dishId (thứ /verify so), nhãn = tên món tiếng Việt."""
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
    sess = data.get("value", data)
    dishes = sess.get("dishes", [])
    if not dishes:
        raise SystemExit("JSON không có value.dishes[] — đưa đúng response GET /api/sessions/{id}.")
    sess_name = re.sub(r'[\\/:*?"<>| ]+', "_", sess.get("name", "session"))
    out_dir = os.path.join(os.path.dirname(__file__), "dotcodes", kind, sess_name)
    os.makedirs(out_dir, exist_ok=True)
    tiles = []
    for d in dishes:
        dish_id, name = d["dishId"], d.get("dishName", d["dishId"])
        path, img = make_one(dish_id, kind, out_dir, label=name, filename=name)
        tiles.append(img)
        print(f"tạo: {path}   <- {dish_id}")
    sheet = make_sheet(tiles, os.path.join(out_dir, f"_SHEET_{sess_name}.png"))
    print(f"\nXong {len(dishes)} mã cho ca '{sess.get('name')}' trong: {out_dir}")
    print(f"Tờ in gộp: {sheet}")


def main():
    args = sys.argv[1:]
    kind = "dm" if "--dm" in args else "qr"
    if "--session" in args:
        json_path = args[args.index("--session") + 1]
        gen_from_session(json_path, kind)
        return
    items = [a for a in args if not a.startswith("-")] or DEFAULT
    out_dir = os.path.join(os.path.dirname(__file__), "dotcodes", kind)
    os.makedirs(out_dir, exist_ok=True)
    for t in items:
        print("tạo:", make_one(t, kind, out_dir)[0])
    label = "Data Matrix" if kind == "dm" else "QR"
    print(f"\nXong {len(items)} mã {label} trong: {out_dir}")
    print("Mở 1 ảnh phóng to trên màn hình rồi chĩa webcam vào, hoặc in ra dán nắp hộp.")
    print("Test đọc:  .venv\\Scripts\\python scan_dotcode.py")


if __name__ == "__main__":
    main()
