"""Bai canh LED qua driver PRE-ADAPTED chinh hang (khong dinh lua) — phan quyet soi day.

User da config JODELL ERG tren pendant (Adapted device). Script:
  1. Doc GetGripperConfig -> lay so hieu kep pendant vua gan
  2. Ban ActGripper + MoveGripper lien tuc 45s qua driver FAIRINO
  3. User nhin LED: sang dung yen = day THONG; nhay cham suot = an DAY.

Chay:  .venv\\Scripts\\python.exe preadapted_led_watch.py
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.58.2"
SECONDS = 45


def main() -> None:
    r = robot_sdk_core.RPC(IP)
    print("  ResetAllError:", r.ResetAllError()); time.sleep(0.5)
    print("  Mode(0):", r.Mode(0)); time.sleep(0.4)
    print("  RobotEnable(1):", r.RobotEnable(1)); time.sleep(0.8)
    print("  GetAxleLuaEnableStatus (phai la 0):", r.GetAxleLuaEnableStatus())

    cfg = r.GetGripperConfig()
    print("  GetGripperConfig:", cfg)   # (err, [number, company, device, softversion])
    if not (isinstance(cfg, tuple) and cfg[0] == 0 and cfg[1]):
        print("!! Khong doc duoc gripper config — pendant da Configure chua?")
        return
    idx = int(cfg[1][0])
    print(f"  → dung INDEX = {idx} (company={cfg[1][1]}, device={cfg[1][2]})")

    print(f"\n########## BAN {SECONDS} GIAY QUA DRIVER PRE-ADAPTED — NHIN LED! ##########")
    t0 = time.time()
    last_banner = -5
    pos = 100
    rc_act = rc_move = None
    while (elapsed := time.time() - t0) < SECONDS:
        if elapsed - last_banner >= 5:
            last_banner = elapsed
            print(f"  ... dang ban ({int(elapsed)}/{SECONDS}s) — LED the nao?")
        r.ResetAllError()
        rc_act = r.ActGripper(idx, 1)
        rc_move = r.MoveGripper(idx, pos, 50, 30, 1000, 0, 0, 0, 0, 0)
        pos = 0 if pos == 100 else 100
        time.sleep(0.25)
    print("########## HET BAI ##########\n")
    print("  rc cuoi: act =", rc_act, "| move =", rc_move)
    print("  GetGripperMotionDone:", r.GetGripperMotionDone())
    print("  GetGripperActivateStatus:", r.GetGripperActivateStatus())
    print("  GetGripperVoltage:", r.GetGripperVoltage())
    r.ResetAllError()


if __name__ == "__main__":
    main()
