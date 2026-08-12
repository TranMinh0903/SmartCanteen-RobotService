"""Thi nghiem TOGGLE — phan xu 'end Lua file is abnormal' la loi FILE hay loi RUNTIME.

Kich ban (user nhin panel canh bao tren pendant suot bai chay):
  1. TAT Protocol enable (SetAxleLuaEnable 0)  → cho 20s — user bam 'Click to clear':
     theo docs, tat enable thi warning PHAI dong duoc.
  2. BAT lai (SetAxleLuaEnable 1) → cho 20s — user quan sat warning quay lai LUC NAO:
     - quay lai NGAY LAP TUC  = file loi tu luc nap (load-time)
     - quay lai sau vai giay / khi co lenh = loi runtime (khi lua chay)
     - KHONG quay lai         = warning cu la di san cu → chay ngay bai LED!

Chay:  .venv\\Scripts\\python.exe lua_toggle_test.py
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.58.2"

r = robot_sdk_core.RPC(IP)
print("  ResetAllError:", r.ResetAllError()); time.sleep(0.5)

print("\n[BUOC 1] TAT Protocol enable — BAM 'Click to clear the alarm information' NGAY DI!")
print("  SetAxleLuaEnable(0):", r.SetAxleLuaEnable(0))
for i in range(20, 0, -5):
    print(f"  ... dang TAT, con {i}s — warning co xoa duoc khong?")
    time.sleep(5)
print("  Trang thai:", r.GetAxleLuaEnableStatus())

print("\n[BUOC 2] BAT lai Protocol enable — NHIN panel xem warning quay lai LUC NAO!")
t0 = time.time()
print("  SetAxleLuaEnable(1):", r.SetAxleLuaEnable(1))
for i in range(4):
    time.sleep(5)
    print(f"  ... da BAT duoc {int(time.time()-t0)}s — warning quay lai chua?")
print("  Trang thai:", r.GetAxleLuaEnableStatus())
print("\nXONG — bao ket qua: (a) xoa duoc khi TAT? (b) quay lai sau bao lau khi BAT?")
