"""BATTERY V1 — validate tầng CAPTURE của webcam (tự động, không cần người).

Đo theo KE_HOACH_VALIDATE_CAMERA.md:
  V1.1  res × FPS thật + độ trễ grab()
  V1.3  chi phí decode Data Matrix theo res:
          - ca XẤU NHẤT: khung KHÔNG có mã (pylibdmtx quét hết khung, timeout 3000ms trần)
          - khung CÓ mã (dán mã tổng hợp từ dotcodes/dm5 vào khung thật) → ms + đọc đúng?
  V1.6  autofocus ổn định: độ nét (Laplacian var) 30s cảnh tĩnh — std lớn = AF "thở"

Kết quả in console + ghi docs/cam_validation_YYYYMMDD.md.
Chạy:  .venv\\Scripts\\python.exe cam_validate.py [--index 1]
"""
from __future__ import annotations
import argparse
import datetime as dt
import os
import statistics
import sys
import time

import cv2
import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

try:
    from pylibdmtx.pylibdmtx import decode as dm_decode
except Exception as e:  # noqa: BLE001
    print(f"pylibdmtx chưa sẵn sàng ({e}) — V1.3 sẽ bị bỏ qua phần DM")
    dm_decode = None

HERE = os.path.dirname(os.path.abspath(__file__))
SEED_CODE = os.path.join(HERE, "dotcodes", "dm5", "Com_Trang.png")
RESOLUTIONS = [(2560, 1440), (1920, 1080), (1280, 720)]
FPS_FRAMES = 60
DECODE_TRIALS = 3
AF_SECONDS = 30


def open_cam(index: int, w: int, h: int):
    cap = cv2.VideoCapture(index, cv2.CAP_MSMF)
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
    cap.set(cv2.CAP_PROP_FPS, 30)
    for _ in range(8):
        cap.read()
    return cap


def paste_code(frame: np.ndarray) -> np.ndarray:
    """Dán mã dm5 (phần vuông, bỏ nhãn chữ) vào giữa khung, cỡ = 15% bề rộng."""
    art = cv2.imread(SEED_CODE)
    sq = art[: art.shape[1], :, :]                     # phần mã vuông phía trên
    side = max(64, int(frame.shape[1] * 0.15))
    sq = cv2.resize(sq, (side, side), interpolation=cv2.INTER_AREA)
    out = frame.copy()
    y0 = (out.shape[0] - side) // 2
    x0 = (out.shape[1] - side) // 2
    out[y0:y0 + side, x0:x0 + side] = sq
    return out


def dm_ms(img: np.ndarray, timeout_ms: int) -> tuple[float, int]:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    t0 = time.perf_counter()
    found = dm_decode(gray, timeout=timeout_ms, max_count=8) if dm_decode else []
    return (time.perf_counter() - t0) * 1000.0, len(found)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", type=int, default=1)
    args = ap.parse_args()

    lines: list[str] = [f"# Cam validation V1 — {dt.date.today()} (index {args.index})", ""]

    def say(s: str) -> None:
        print(s)
        lines.append(s)

    say("## V1.1 + V1.3 — res × FPS × decode")
    say("| xin | nhận | FPS | grab ms | DM không-mã ms (trần 3000) | DM có-mã ms | đọc được |")
    say("|---|---|---|---|---|---|---|")
    for w, h in RESOLUTIONS:
        cap = open_cam(args.index, w, h)
        if cap is None:
            say(f"| {w}x{h} | KHÔNG MỞ ĐƯỢC | | | | | |")
            continue
        aw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        ah = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        grabs = []
        t0 = time.perf_counter()
        frame = None
        for _ in range(FPS_FRAMES):
            g0 = time.perf_counter()
            ok, frame = cap.read()
            grabs.append((time.perf_counter() - g0) * 1000.0)
        fps = FPS_FRAMES / (time.perf_counter() - t0)
        empty_ms = with_ms = -1.0
        n_found = 0
        if frame is not None and dm_decode:
            empty_ms = statistics.median(dm_ms(frame, 3000)[0] for _ in range(DECODE_TRIALS))
            synth = paste_code(frame)
            trials = [dm_ms(synth, 3000) for _ in range(DECODE_TRIALS)]
            with_ms = statistics.median(t[0] for t in trials)
            n_found = trials[-1][1]
        say(f"| {w}x{h} | {aw}x{ah} | {fps:.1f} | {statistics.median(grabs):.0f} "
            f"| {empty_ms:.0f} | {with_ms:.0f} | {'✅' if n_found else '❌'} ({n_found}) |")
        cap.release()
        time.sleep(0.5)

    say("")
    say(f"## V1.6 — autofocus ổn định ({AF_SECONDS}s cảnh tĩnh @1920x1080)")
    cap = open_cam(args.index, 1920, 1080)
    if cap is None:
        say("không mở được cam")
    else:
        sharps = []
        t_end = time.time() + AF_SECONDS
        while time.time() < t_end:
            ok, f = cap.read()
            if ok and f is not None:
                hh, ww = f.shape[:2]
                crop = f[hh // 4: 3 * hh // 4, ww // 4: 3 * ww // 4]
                g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                sharps.append(cv2.Laplacian(g, cv2.CV_64F).var())
            time.sleep(0.5)
        cap.release()
        if sharps:
            mean = statistics.mean(sharps)
            std = statistics.pstdev(sharps)
            cv = 100 * std / mean if mean else 0
            say(f"- độ nét: mean={mean:.0f}, std={std:.0f} (CV={cv:.0f}%) trên {len(sharps)} mẫu")
            say(f"- kết luận: {'ổn định (CV<15%) — AF không thở' if cv < 15 else 'DAO ĐỘNG — AF hunt hoặc rung, cần xem xét khóa nét'}")

    out_dir = os.path.join(HERE, "docs")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, f"cam_validation_{dt.date.today():%Y%m%d}.md")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"\nBáo cáo: {out}")


if __name__ == "__main__":
    main()
