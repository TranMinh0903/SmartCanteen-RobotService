"""Probe webcam + decode mã — bài nghiệm thu camera cho trạm scan.

Chạy:  .venv\\Scripts\\python.exe scan_probe.py [--index 1] [--seconds 15]

- In độ phân giải THẬT camera trả về (không phải con số xin).
- Quét liên tục N giây bằng đúng đường decode của service (app.vision.codes.detect
  = QR + Data Matrix theo CODE_KIND trong .env).
- Mỗi mã đọc được: in payload + kích thước mã trên khung (px) + số lần đọc trúng.
- Kết thúc: lưu khung cuối (vẽ khung xanh quanh mã) ra scan_probe_last.jpg.

Cách nghiệm thu khi mua cam mới / chọn chỗ gắn: đặt nhãn mã ở ĐÚNG khoảng cách
dự kiến gắn cam → chạy script → mã phải đọc trúng ổn định (hit rate ≥ 80%).
"""
from __future__ import annotations
import argparse
import time
from collections import Counter

import cv2

from app.config import settings
from app.vision import codes
from app.vision.camera import get_camera, release_camera


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", type=int, default=None, help="index camera (mặc định CAM_INTAKE_INDEX)")
    ap.add_argument("--seconds", type=int, default=15, help="thời gian quét")
    args = ap.parse_args()

    idx = settings.CAM_INTAKE_INDEX if args.index is None else args.index
    cam = get_camera(idx)
    if not cam.open():
        print(f"KHONG mo duoc camera index {idx} — kiem tra day cam / index khac (0/1/2)")
        return

    frame = cam.grab()
    if frame is None:
        print("Camera mo duoc nhung khong grab duoc khung hinh")
        release_camera(idx)
        return
    h, w = frame.shape[:2]
    print(f"Camera index {idx}: {w}x{h} ({'720p' if h == 720 else '1080p' if h == 1080 else f'{h}p'})")
    print(f"CODE_KIND={settings.CODE_KIND} | quet {args.seconds}s — dua nhan ma vao khung hinh...")

    hits: Counter[str] = Counter()
    sizes: dict[str, int] = {}
    n_frames = 0
    last_annotated = frame
    t_end = time.time() + args.seconds
    while time.time() < t_end:
        frame = cam.grab()
        if frame is None:
            continue
        n_frames += 1
        found = codes.detect(frame)
        for payload, pts in found:
            hits[payload] += 1
            x0, y0 = pts[:, 0].min(), pts[:, 1].min()
            x1, y1 = pts[:, 0].max(), pts[:, 1].max()
            sizes[payload] = max(sizes.get(payload, 0), int(x1 - x0))
            cv2.polylines(frame, [pts.reshape(-1, 1, 2)], True, (0, 255, 0), 2)
            cv2.putText(frame, payload, (int(x0), max(20, int(y0) - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        if found:
            last_annotated = frame

    release_camera(idx)
    print(f"\nKet qua sau {n_frames} khung:")
    if not hits:
        print("  KHONG doc duoc ma nao — thu: dua nhan gan/xa hon, them anh sang, giu nhan phang")
    for payload, n in hits.most_common():
        rate = 100 * n // max(1, n_frames)
        print(f"  '{payload}': trung {n}/{n_frames} khung (~{rate}%), rong ~{sizes[payload]}px"
              f" {'✅ on dinh' if rate >= 80 else '⚠️ chap chon — can gan hon/net hon' if rate >= 30 else '❌ qua yeu'}")
    out = "scan_probe_last.jpg"
    cv2.imwrite(out, last_annotated)
    print(f"\nKhung cuoi (co ve khung ma) luu tai: {out}")


if __name__ == "__main__":
    main()
