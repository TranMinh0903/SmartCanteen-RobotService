"""Chẩn đoán nhanh robot: mã lỗi + thử reset/enable.

⚠️ THOÁT uvicorn / teach_record.py TRƯỚC (1 robot = 1 kết nối RPC).
Chạy:  .venv\\Scripts\\python check_robot.py
       .venv\\Scripts\\python check_robot.py 192.168.58.2
"""
import sys
import os
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core  # noqa: E402

IP = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "192.168.58.2"

r = robot_sdk_core.RPC(IP)
print("SDK          :", r.GetSDKVersion())
print("ErrorCode    :", r.GetRobotErrorCode(), " (mong đợi [0, [0, 0]])")

print("\n--- thử ResetAllError (chỉ xóa được nếu E-stop ĐÃ NHẢ hẳn) ---")
print("ResetAllError:", r.ResetAllError())
time.sleep(0.6)
print("ErrorCode sau:", r.GetRobotErrorCode())

print("\n--- thử Mode(0) + Enable ---")
print("Mode(0)      :", r.Mode(0)); time.sleep(0.3)
print("RobotEnable  :", r.RobotEnable(1))

print("""
=> ErrorCode vẫn KHÁC [0,[0,0]] và/hoặc RobotEnable != 0
   => còn E-stop / mạch an toàn ĐANG MỞ:
      - Xoay cho MỌI nút E-stop bật cao lên (hộp vàng, pendant, control box).
      - Kiểm đầu nối an toàn trên control box (mới gắn gripper có lỡ đụng?).
      - Chưa hết -> TẮT-BẬT nguồn control box (power-cycle).
""")
