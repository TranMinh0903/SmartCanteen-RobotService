"""Chẩn đoán rc=14: đọc trạng thái controller + thử wiggle nhỏ + đọc mã lỗi NGAY SAU khi fail.

Chạy khi uvicorn ĐÃ TẮT (robot chỉ nhận 1 kết nối RPC):
    .venv\\Scripts\\python.exe probe_rc14.py
An toàn: chỉ xoay J6 +5 độ rồi về (như demo_safe_move), không tới teaching point nào.
"""
import time

from app.robot.sdk.robot_sdk_core import RPC  # SDK đã vá MoveL 33 phần tử

IP = "192.168.58.2"


def show(label, fn):
    try:
        v = fn()
        print(f"  {label:28} = {v}")
        return v
    except Exception as e:  # noqa: BLE001
        print(f"  {label:28} ! {type(e).__name__}: {e}")
        return None


r = RPC(ip=IP)
print(f"== Nối {IP} OK ==")

print("\n-- Trạng thái TRƯỚC --")
show("GetRobotErrorCode", lambda: r.GetRobotErrorCode())
show("IsInDragTeach", lambda: r.IsInDragTeach())
show("GetActualJointPosDegree", lambda: r.GetActualJointPosDegree())
for name in ("GetRobotMotionDone", "GetSafetyCode", "GetRobotCurMode", "GetSpeed"):
    if hasattr(r, name):
        show(name, lambda n=name: getattr(r, n)())

print("\n-- Xả lỗi + auto mode + enable (log từng rc) --")
show("ResetAllError", lambda: r.ResetAllError())
time.sleep(0.5)
show("Mode(0)", lambda: r.Mode(0))
time.sleep(0.5)
show("RobotEnable(1)", lambda: r.RobotEnable(1))
time.sleep(1.0)
show("GetRobotErrorCode (sau enable)", lambda: r.GetRobotErrorCode())

print("\n-- Wiggle an toàn: J6 +5 độ rồi về --")
err, j = r.GetActualJointPosDegree()
print(f"  joints hiện tại err={err} j={j}")
if err == 0 and j:
    tgt = list(j)
    tgt[5] += 5.0
    rc1 = r.MoveJ(tgt, tool=0, user=0, vel=10, ovl=30)
    print(f"  MoveJ +5deg  rc={rc1}")
    print("  >>> MÃ LỖI NGAY SAU MOVE (đây là cái cần):")
    show("GetRobotErrorCode", lambda: r.GetRobotErrorCode())
    if hasattr(r, "GetSafetyCode"):
        show("GetSafetyCode", lambda: r.GetSafetyCode())
    if rc1 == 0:
        rc2 = r.MoveJ(list(j), tool=0, user=0, vel=10, ovl=30)
        print(f"  MoveJ về chỗ cũ rc={rc2}")
else:
    print("  ⛔ không đọc được joints — bỏ qua wiggle")

print("\n== XONG ==")
