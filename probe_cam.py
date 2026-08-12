"""Do camera: mo -> doc 1 khung -> DONG ngay (khong giu device)."""
import cv2, time
BK = {"msmf": cv2.CAP_MSMF, "dshow": cv2.CAP_DSHOW}
for name, api in BK.items():
    for idx in range(0, 4):
        cap = cv2.VideoCapture(idx, api)
        if not cap.isOpened():
            cap.release(); print(f"{name:6s} idx={idx}  -> khong mo duoc"); continue
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        ok = False
        for _ in range(8):
            ok, frame = cap.read()
            if ok and frame is not None: break
            time.sleep(0.1)
        if ok and frame is not None:
            print(f"{name:6s} idx={idx}  -> OK  {frame.shape[1]}x{frame.shape[0]}  mean={frame.mean():.1f}")
        else:
            print(f"{name:6s} idx={idx}  -> mo duoc NHUNG khong doc duoc khung")
        cap.release(); time.sleep(0.3)
