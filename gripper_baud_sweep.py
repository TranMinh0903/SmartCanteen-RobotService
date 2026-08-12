"""VONG 1 — quet baud cho JODELL EPG40-050 qua driver End-Lua v3 (addr 9 co dinh).

Nguyen ly: lua v3 tren controller phat khung FC06/FC04 toi addr 9. Neu bus dang
sai baud so voi gripper thi kep KHONG BAO GIO thay khung → doi baud bus bang
SetAxleCommunicationParam roi bam ActGripper/MoveGripper o TUNG baud.
Trung baud → kep tra loi → activate xong, MoveGripper rc=0 + ham kep NHUC NHICH.

Chay:  .venv\\Scripts\\python.exe gripper_baud_sweep.py
AN TOAN: chi dung robot_sdk_core.RPC + API SDK chinh thuc. KHONG raw socket,
KHONG AxleLuaUpload, KHONG dong den arm (chi gripper).
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.58.2"
INDEX = 1          # id gripper theo SetAxleLuaGripperFunc (duong lua) — KHONG phai 2 (pendant)
SPAM_SECONDS = 6   # thoi gian doi bao lenh moi baud de user quan sat LED

# ma baud FAIRINO: 1=9600 2=14400 3=19200 4=38400 5=56000 6=67600 7=115200 8=128000
# JODELL ho tro: 115200(mac dinh) 57600 38400 19200 9600 4800 → thu het 8 ma cho chac
BAUDS = [(7, 115200), (4, 38400), (3, 19200), (1, 9600), (5, 56000), (2, 14400), (6, 67600), (8, 128000)]


def main() -> None:
    r = robot_sdk_core.RPC(IP)
    print(">>> Ket noi OK. Don loi + enable ...")
    print("  ResetAllError:", r.ResetAllError()); time.sleep(0.6)
    print("  Mode(0):", r.Mode(0)); time.sleep(0.5)
    print("  RobotEnable(1):", r.RobotEnable(1)); time.sleep(1.0)

    st = r.GetAxleLuaEnableStatus()
    print("  GetAxleLuaEnableStatus:", st)
    if not (isinstance(st, tuple) and st[0] == 0 and st[1] == 1):
        print("!! End-Lua chua enable — Vong 1 can lua v3 dang chay. Dung lai.")
        return

    orig = r.GetAxleCommunicationParam()
    print("  GetAxleCommunicationParam (goc):", orig)
    if not (isinstance(orig, tuple) and orig[0] == 0):
        print("!! Khong doc duoc comm param goc. Dung lai.")
        return
    _, o_baud, o_data, o_stop, o_verify, o_timeout, o_times, o_period = orig

    results = []
    for code, human in BAUDS:
        print(f"\n================ BAUD {human} (ma {code}) — NHIN LED/NGON KEP ================")
        r.ResetAllError(); time.sleep(0.8)   # xa loi "485 timeout" cua baud truoc — khong xa thi ActGripper bi tu choi rc=14
        rc_set = r.SetAxleCommunicationParam(code, o_data, o_stop, o_verify, o_timeout, o_times, o_period)
        print(f"  SetAxleCommunicationParam -> rc={rc_set}")
        if rc_set != 0:
            results.append((human, "set-baud FAIL", rc_set, None, None))
            continue
        time.sleep(0.6)

        rc_a0 = r.ActGripper(INDEX, 0); time.sleep(0.8)
        rc_a1 = r.ActGripper(INDEX, 1); time.sleep(2.5)
        print(f"  ActGripper reset={rc_a0} activate={rc_a1}")

        move_rcs = []
        t_end = time.time() + SPAM_SECONDS
        pos = 100
        while time.time() < t_end:
            move_rcs.append(r.MoveGripper(INDEX, pos, 50, 30, 1500, 0, 0, 0, 0, 0))
            pos = 0 if pos == 100 else 100
            time.sleep(0.3)
        done = r.GetGripperMotionDone()
        act = r.GetGripperActivateStatus()      # (err, fault, bitmask kep da kich hoat)
        volt = r.GetGripperVoltage()            # (err, fault, dien ap 0.1V) — bus chet thi 0
        from collections import Counter
        print(f"  MoveGripper rc: {dict(Counter(move_rcs))} | MotionDone={done}")
        print(f"  ActivateStatus={act} | Voltage={volt}")

        # CHAN LY: bit INDEX cua bitmask chi bat khi lua nhan duoc FC04 tra loi that
        activated = isinstance(act, tuple) and len(act) >= 3 and ((int(act[2]) >> INDEX) & 1) == 1
        moved = isinstance(done, tuple) and done[0] == 0 and list(done[1]) == [0, 1]
        hit = activated or moved
        results.append((human, "✅ CO PHAN HOI" if hit else "im lang", rc_a1,
                        dict(Counter(move_rcs)), (done, act, volt)))
        if hit:
            print(f"\n🎯🎯🎯 BAUD {human} CO PHAN HOI THAT (activated={activated}, moved={moved})!")
            break

    print(f"\n>>> Tra bus ve baud goc (ma {o_baud}) ...")
    hit_any = any(x[1].startswith("✅") for x in results)
    if not hit_any:
        print("  restore:", r.SetAxleCommunicationParam(o_baud, o_data, o_stop, o_verify, o_timeout, o_times, o_period))

    print("\n================ TONG KET VONG 1 ================")
    for human, verdict, a1, mv, done in results:
        print(f"  {human:>7}: {verdict:>14} | activate={a1} move={mv} done={done}")
    if not hit_any:
        print("\n→ Ca 8 baud im lang o addr 9 → sang VONG 2 (SCAN lua quet addr 1-9 × baud)")
        print("  hoac cung co them chan doan LOI DAY (LED van nhay cham suot bai quet).")


if __name__ == "__main__":
    main()
