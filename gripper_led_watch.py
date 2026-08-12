"""Bai CANH LED — phuc hoi lua loi roi ban khung lien tuc 45s o 115200.

USER NHIN LED TREN KEP trong suot bai chay:
  - nhay cham (~2s/nhip)  = khung KHONG toi kep (day dut / lua khong chay)
  - sang DUNG YEN         = kep DANG NHAN duoc khung (thong lop 1!)
  - nhay NHANH (1s/nhip)  = kep nhan duoc nhung che lenh (sai dinh dang) — van la THONG lop 1

Chay:  .venv\\Scripts\\python.exe gripper_led_watch.py
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

_args = sys.argv[1:]
IP = next((a for a in _args if not a.isdigit()), "192.168.58.2")
SECONDS = int(next((a for a in _args if a.isdigit()), 45))
INDEX = 1


def main() -> None:
    r = robot_sdk_core.RPC(IP)
    print(">>> Don loi + phuc hoi lua ...")
    print("  ResetAllError:", r.ResetAllError()); time.sleep(0.6)
    print("  SetRecoverAxleLuaErr(1):", r.SetRecoverAxleLuaErr(1)); time.sleep(1.0)
    print("  ResetAllError:", r.ResetAllError()); time.sleep(0.6)
    print("  Mode(0):", r.Mode(0)); time.sleep(0.5)
    print("  RobotEnable(1):", r.RobotEnable(1)); time.sleep(1.0)
    print("  GetAxleLuaEnableStatus:", r.GetAxleLuaEnableStatus())
    print("  GetAxleCommunicationParam:", r.GetAxleCommunicationParam())

    print(f"\n########## BAT DAU BAN {SECONDS} GIAY — NHIN LED TREN KEP NGAY BAY GIO ##########")
    t0 = time.time()
    last_banner = 0
    pos = 100
    rc_act = rc_move = None
    while (elapsed := time.time() - t0) < SECONDS:
        if elapsed - last_banner >= 5:
            last_banner = elapsed
            print(f"  ... dang ban ({int(elapsed)}/{SECONDS}s) — LED the nao?")
        rc_act = r.ActGripper(INDEX, 1)
        rc_move = r.MoveGripper(INDEX, pos, 50, 30, 1000, 0, 0, 0, 0, 0)
        pos = 0 if pos == 100 else 100
        time.sleep(0.25)
    print("########## HET BAI BAN ##########\n")

    print("  rc cuoi: act =", rc_act, "| move =", rc_move)
    print("  GetGripperMotionDone:", r.GetGripperMotionDone())
    print("  GetGripperActivateStatus:", r.GetGripperActivateStatus())
    print("  GetGripperVoltage:", r.GetGripperVoltage())
    print("  GetAxleLuaEnableStatus:", r.GetAxleLuaEnableStatus())
    print("  GetAxleLuaEnableDevice:", r.GetAxleLuaEnableDevice())
    print("  GetAxleLuaGripperFunc(1):", r.GetAxleLuaGripperFunc(1))
    r.ResetAllError()


if __name__ == "__main__":
    main()
