"""Test Arm THẬT đi ĐÚNG lane -> ĐÚNG ô đặt bằng teaching point (MoveJ, an toàn).

Dùng điểm đã dạy trong teaching_points.json: HOME, S1_L1..L3, PLACE_S1_1..6.
Gripper hư -> chỉ CHUYỂN ĐỘNG (không kẹp). Đường đi + vị trí thì ĐÚNG.

⚠️ ĐIỀU KIỆN AN TOÀN:
   - Điểm phải được dạy KHI ĐÃ GẮN gripper này (không thì gripper chìa thêm ~30cm -> đâm kệ).
   - THOÁT teach_record.py / test khác TRƯỚC (1 robot = 1 kết nối).
   - Tay gần E-stop, vùng trống. Chạy CHẬM, canh từng điểm.

Chạy:
   .venv\\Scripts\\python test_lane_place.py                       # HOME -> S1_L1 -> HOME (thử 1 lane)
   .venv\\Scripts\\python test_lane_place.py 10 20                 # vel ovl chậm hơn
   .venv\\Scripts\\python test_lane_place.py 12 25 HOME S1_L1 PLACE_S1_1 HOME   # tự chọn chuỗi
"""
import sys
import os
import logging

logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
sys.path.insert(0, os.path.dirname(__file__))
from app.config import settings          # noqa: E402
from app.robot.fleet import fleet        # noqa: E402
from app.robot.teaching import load_points  # noqa: E402

# Mặc định AN TOÀN: chỉ thử về HOME -> tới 1 lane -> về HOME (canh khoảng hở gripper trước khi đi xa hơn).
DEFAULT_SEQ = ["HOME", "S1_L1", "HOME"]


def main():
    vel = float(sys.argv[1]) if len(sys.argv) > 1 else 12.0
    ovl = float(sys.argv[2]) if len(sys.argv) > 2 else 25.0
    seq = sys.argv[3:] if len(sys.argv) > 3 else DEFAULT_SEQ

    pts = load_points()
    missing = [n for n in dict.fromkeys(seq) if n not in pts]
    if missing:
        print("Thiếu teaching point:", missing, "| có sẵn:", list(pts.keys()))
        return
    print("Trình tự:", " -> ".join(seq), f"| vel={vel} ovl={ovl}")

    arm = fleet.get(settings.DEMO_STATION)     # S1
    if not arm.connect():
        print("Không kết nối được robot.")
        return

    # KIỂM TRA VÙNG AN TOÀN (soft limit khớp) TRƯỚC KHI CHẠY
    print("--- Soft limit từng điểm ---")
    bad = False
    for name in dict.fromkeys(seq):
        okc, warns = arm.check_joints(pts[name]["joints"])
        print(f"  [{name}] " + ("; ".join(warns) if warns else "OK"))
        bad = bad or not okc
    if bad:
        print("=> ⛔ CÓ ĐIỂM VƯỢT VÙNG AN TOÀN — dạy lại điểm đó (teach_record.py) trước khi chạy.")
        return

    input(f"Sẵn sàng? Tay gần E-stop, vùng trống, canh khoảng hở gripper. Enter để chạy (vel{vel})... ")
    ok = arm.run_sequence(seq, vel=vel, ovl=ovl)
    print("=> KẾT QUẢ:", "OK — robot chạy hết trình tự" if ok else "LỖI (xem log)")


if __name__ == "__main__":
    main()
