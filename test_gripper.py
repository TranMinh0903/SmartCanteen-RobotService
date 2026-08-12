"""Test GRIPPER JODELL EPG40-050 (kep dien, RS485) — dieu khien bang MoveGripper.

DIEU KIEN: gripper JODELL phai da duoc CAU HINH tren WEB PENDANT FAIRINO truoc
(pendant gan "index" + chon hang/model). Neu chua config o pendant -> MoveGripper se loi.

Chay:  .venv\\Scripts\\python test_gripper.py
       .venv\\Scripts\\python test_gripper.py 192.168.58.2

NHIN HAM KEP khi chay. GIU TAY/NGON XA HAM KEP (kep co the bop manh).
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "app", "robot", "sdk"))
import robot_sdk_core

IP = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else "192.168.58.2"

# ==== chinh cho JODELL EPG40-050 (do bang test nay) ====
INDEX   = 1        # so hieu gripper THEO GetGripperConfig [1,6,1,0] — pre-adapted JODELL ERG (12/08, driver nay dieu khien duoc EPG40-050)
OPEN_P  = 0        # % vi tri MO  — EPG qua driver ERG: thang NGUOC, 0=MO HET / 100=DONG HET (do 12/08)
CLOSE_P = 70       # % vi tri DONG (kep to)
VEL     = 50       # % toc do
FORCE   = 40       # % luc (dung qua manh vo to)
GTYPE   = 0        # 0 = kep song song (EPG40)
MAXT    = 10000    # ms cho toi da


def move(r, tag, pos):
    rc = r.MoveGripper(INDEX, pos, VEL, FORCE, MAXT, 0, GTYPE, 0, 0, 0)  # block=0: cho xong
    time.sleep(1.0)
    done = r.GetGripperMotionDone()   # (err, [fault, done]) — fault=1 la kep dang LOI
    print(f"  MoveGripper {tag} pos={pos} -> rc={rc} | [fault,done]={done}")


r = robot_sdk_core.RPC(IP)
print(">>> ResetAllError (xoa loi cu, vd Mode tra 14) ...")
print("  ResetAllError:", r.ResetAllError()); time.sleep(0.6)
print(">>> Mode/Enable ...")
print("  Mode:", r.Mode(0)); time.sleep(0.5)
print("  Enable:", r.RobotEnable(1)); time.sleep(1.0)

print(">>> GripperConfig (kiem tra pendant da cau hinh chua):")
print("  GetGripperConfig:", r.GetGripperConfig())   # [number, company, device, softver]

print(f">>> ActGripper(index={INDEX}) RESET(0) -> ACTIVATE(1), cho ky cho kep tu can chinh ...")
print("  ActGripper(reset 0):", r.ActGripper(INDEX, 0)); time.sleep(1.5)
print("  ActGripper(act   1):", r.ActGripper(INDEX, 1)); time.sleep(4.0)
print("  MotionDone sau activate:", r.GetGripperMotionDone())

print(">>> NHIN HAM KEP! MO -> DONG -> MO")
move(r, "MO",   OPEN_P);  time.sleep(1.5)
move(r, "DONG", CLOSE_P); time.sleep(1.5)
move(r, "MO",   OPEN_P);  time.sleep(1.0)
print("  GetGripperMotionDone:", r.GetGripperMotionDone())

print("""
=> rc=0 va ham kep MO-DONG-MO = JODELL chay duoc voi MoveGripper.
   rc!=0 hoac GetGripperConfig loi:
     - Vao WEB PENDANT FAIRINO -> muc Gripper -> chon hang JODELL + model EPG40 -> Activate -> test tay.
     - Ghi lai INDEX pendant gan, dien vao dau file nay + app/config.py (GRIPPER_INDEX).
   Neu pendant KHONG co JODELL -> phai dieu khien bang Modbus RS485 (can manual JODELL).

   Sau khi chay OK: chinh OPEN_P/CLOSE_P cho vua duong kinh to, roi copy so do vao
   app/config.py (GRIPPER_OPEN_POS / GRIPPER_CLOSE_POS / GRIPPER_INDEX ...).
""")
