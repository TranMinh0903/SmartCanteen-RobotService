"""DAY DO KEP (teach gripper) — chinh do dong/mo TRUC TIEP bang mat, het doan mo.

Chay (nho TAT service truoc vi robot chi cho 1 ket noi):
    .venv\\Scripts\\python.exe teach_gripper.py

Lenh go trong tool:
    0..100   -> ngon chay toi % do NGAY (0 = MO HET, 100 = DONG HET — thang EPG)
    o        -> mo het (0%)
    c        -> dong tu tu luc nhe (30%) toi het — dat TO vao giua ngon truoc,
                ngon se DUNG LAI khi cham to -> doc vi tri dung = so % cua to
    r        -> doc vi tri/dong dien hien tai cua kep
    f 20..90 -> doi luc kep (%% force, mac dinh 30 — to giay nen <=40)
    q        -> thoat + in huong dan chot so vao config

Quy trinh chuan:
    1) go `o` (mo het)  2) dat to vao giua ngon  3) go `c` (dong cham, tu dung khi cham to)
    4) go `r` xem % dung  5) thu nhac to bang tay xem co chac khong
    6) CLOSE_POS = % dung + 3~5 (de co luc ep); OPEN_POS = 0
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.58.2"
INDEX = 1
FORCE = 30      # % luc — to giay dung <=40 keo mop
VEL_CAL = 30    # % toc do cham de quan sat + kep tu dung chinh xac

r = robot_sdk_core.RPC(IP)
print("ResetAllError:", r.ResetAllError()); time.sleep(0.5)
r.Mode(0); time.sleep(0.3)
r.RobotEnable(1); time.sleep(0.8)
print("ActGripper(reset):", r.ActGripper(INDEX, 0)); time.sleep(1.2)
print("ActGripper(activate):", r.ActGripper(INDEX, 1)); time.sleep(3.0)
print("\n=== SAN SANG — go lenh (0..100 / o / c / r / f <luc> / q) ===")
print("Thang EPG: 0 = MO HET | 100 = DONG HET\n")


def move(pos: int, vel: int = VEL_CAL) -> None:
    rc = r.MoveGripper(INDEX, int(pos), vel, FORCE, 8000, 0, 0, 0, 0, 0)
    time.sleep(0.6)
    _, _, cur = r.GetGripperCurPosition()
    print(f"  -> lenh {pos}% (luc {FORCE}%) rc={rc} | vi tri doc lai: {cur}%")


while True:
    try:
        cmd = input("kep> ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        break
    if not cmd:
        continue
    if cmd == "q":
        break
    elif cmd == "o":
        move(0)
    elif cmd == "c":
        print("  dong CHAM — ngon se tu DUNG khi cham vat...")
        move(100, vel=15)
    elif cmd == "r":
        _, _, cur = r.GetGripperCurPosition()
        _, _, amp = r.GetGripperCurCurrent()
        print(f"  vi tri: {cur}% | dong dien: {amp}%")
    elif cmd.startswith("f"):
        try:
            FORCE = max(10, min(90, int(cmd[1:].strip())))
            print(f"  luc kep = {FORCE}%")
        except ValueError:
            print("  vd: f 35")
    else:
        try:
            move(max(0, min(100, int(cmd))))
        except ValueError:
            print("  lenh la: 0..100 / o / c / r / f <luc> / q")

print("""
=== CHOT SO ===
Lay % ngon DUNG khi om to (lenh `c` roi `r`), cong them 3~5%:
  app/config.py : GRIPPER_CLOSE_POS = <so do>   |  GRIPPER_OPEN_POS = 0
  GRIPPER_FORCE = %s (luc dang dung thay chac tay)
Xong bao Claude restart service la /arm/play dung so moi.
""" % FORCE)
