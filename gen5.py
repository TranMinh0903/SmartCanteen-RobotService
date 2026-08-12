# -*- coding: utf-8 -*-
"""Gen dotcode Data Matrix cho dishName THAT trong BE. Payload = ĐÚNG dishName
(BE chua gui expectedCode -> Edge fallback dishName; xem schemas.Item.expected_code).
Doc ten tu dotcodes/dm5_names.txt (DB xuat -> dung dau tuyet doi).
Ten FILE la ASCII (tranh loi cv2 voi path unicode tren Windows) nhung PAYLOAD giu dau.
Verify: decode lai -> payload == dishName => "ma dung".

Chay:  .venv\\Scripts\\python gen5.py
"""
import os
import sys
import unicodedata
import cv2
import numpy as np
from app.vision.codes import encode_datamatrix
from pylibdmtx.pylibdmtx import decode as dm_decode

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(__file__)
names_file = os.path.join(HERE, "dotcodes", "dm5_names.txt")
DISHES = [l.strip() for l in open(names_file, encoding="utf-8") if l.strip()]
OUT = os.path.join(HERE, "dotcodes", "dm5")
os.makedirs(OUT, exist_ok=True)
SIZE, QUIET, LABEL_H = 480, 40, 72


def ascii_name(s: str) -> str:
    s = s.replace("Đ", "D").replace("đ", "d")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().strip() or "dish"


def make(text: str) -> str:
    img = encode_datamatrix(text)
    if img is None:
        raise RuntimeError("pylibdmtx chua cai")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    img = cv2.resize(img, (SIZE, SIZE), interpolation=cv2.INTER_NEAREST)
    img = cv2.copyMakeBorder(img, QUIET, QUIET, QUIET, QUIET, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    w = img.shape[1]
    label = np.full((LABEL_H, w, 3), 255, np.uint8)
    cv2.putText(label, ascii_name(text), (QUIET, LABEL_H - 26),
                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    out = np.vstack([img, label])
    path = os.path.join(OUT, ascii_name(text).replace(" ", "_") + ".png")
    cv2.imwrite(path, out)
    return path


print(f"=== GEN {len(DISHES)} DOTCODE Data Matrix (payload = dishName) ===")
made = []
for d in DISHES:
    p = make(d)
    made.append((d, p))
    print(f"  {os.path.basename(p):28s} <= payload {d!r}")

print("\n=== VERIFY round-trip (decode lai byte-exact) ===")
ok_all = True
for d, p in made:
    res = dm_decode(cv2.imread(p), max_count=1)
    payload = res[0].data.decode("utf-8", "ignore") if res else None
    ok = (payload == d)
    ok_all = ok_all and ok
    print(f"  {'OK ' if ok else 'SAI'} {os.path.basename(p):28s} decode={payload!r}")

print("\n" + ("=> TAT CA MA DUNG (decode == dishName 100%)." if ok_all else "=> CO MA LECH — xem lai!"))
