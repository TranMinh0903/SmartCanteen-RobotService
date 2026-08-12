"""DO chu ky MoveL firmware chap nhan — goi MoveL toi VI TRI HIEN TAI (khong di chuyen).

An toan: desc_pos = tcp HIEN TAI + vel THAP -> chu ky sai bi -502 (khong chay); chu ky dung
         thi MoveL toi cho dang dung -> gan nhu khong nhuc nhich. VAN de sẵn E-STOP.

Chay: .venv\\Scripts\\python moveL_probe.py     (dong pendant + tat RUN.bat truoc)
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

IP = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "192.168.58.2"
r = robot_sdk_core.RPC(IP)
r.Mode(0); time.sleep(0.3); r.RobotEnable(1); time.sleep(0.8)
e1, tcp = r.GetActualTCPPose()
e2, jnt = r.GetActualJointPosDegree()
print("tcp   =", [round(x, 2) for x in tcp], "err", e1)
print("joints=", [round(x, 2) for x in jnt], "err", e2)
if e1 != 0 or e2 != 0:
    print("!! khong doc duoc tu the -> dung"); sys.exit()

VEL = 5.0                    # THAP cho an toan
D, T, U, J = tcp, 0, 0, jnt
AC, OV, BR, BM = 0.0, 100.0, -1.0, 0
EX, SR, OF, OP = [0.0]*4, 0, 0, [0.0]*6
CF, VA, OS, SP = -1, 0, 0, 10

# 2 KIEU thu tu (co / khong blendMode), cat dan tu 10 -> het
orderA = [D, T, U, J, VEL, AC, OV, BR, BM, EX, SR, OF, OP, CF, VA, OS, SP]   # co blendMode
orderB = [D, T, U, J, VEL, AC, OV, BR, EX, SR, OF, OP, CF, VA, OS, SP]        # KHONG blendMode

def probe(tag, order, lo, hi):
    for n in range(lo, hi + 1):
        if n > len(order): break
        try:
            rc = r.robot.MoveL(*order[:n])
            hit = "   <=== rc=0 CHAP NHAN !!!" if rc == 0 else ""
            print(f"  {tag} n={n:2d}: rc={rc}{hit}")
        except Exception as ex:  # noqa: BLE001
            print(f"  {tag} n={n:2d}: FAULT {str(ex)[:64]}")
        time.sleep(0.25)

print("\n=== KIEU A (co blendMode) ===");  probe("A", orderA, 10, 16)
print("\n=== KIEU B (khong blendMode) ==="); probe("B", orderB, 10, 15)

print("\n=== CONTROL MoveJ (biet chac chay) ===")
try:
    rc = r.robot.MoveJ(J, D, T, U, VEL, AC, OV, EX, -1.0, OF, OP)
    print("  MoveJ(11) rc=", rc, "(0 = firmware nhan MoveJ binh thuong)")
except Exception as ex:  # noqa: BLE001
    print("  MoveJ FAULT:", str(ex)[:64])
