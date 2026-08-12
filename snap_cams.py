"""Chup 1 khung tu tung index (msmf) -> luu PNG de nhin tan mat."""
import cv2, time
for idx in (0, 1):
    cap = cv2.VideoCapture(idx, cv2.CAP_MSMF)
    if not cap.isOpened():
        print(f"idx={idx}: khong mo duoc"); cap.release(); continue
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    frame = None
    for _ in range(10):
        ok, f = cap.read()
        if ok and f is not None: frame = f
        time.sleep(0.12)
    if frame is not None:
        small = cv2.resize(frame, (640, 360))
        cv2.imwrite(f"cam{idx}.png", small)
        print(f"idx={idx}: da luu cam{idx}.png  mean={frame.mean():.1f}")
    else:
        print(f"idx={idx}: khong doc duoc khung")
    cap.release(); time.sleep(0.5)
