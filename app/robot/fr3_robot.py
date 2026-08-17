"""Điều khiển 1 cánh tay FAIRINO FR3 — bọc fairino Python SDK.

DRY_RUN=True → không kết nối robot thật, chỉ log (để test logic / demo).
Pattern mượn từ dự án cờ (FR5Robot trong robot_VIP.py).
"""
from __future__ import annotations
import logging
import time
from app.config import settings

log = logging.getLogger("fr3")


class FR3Robot:
    def __init__(self, station: str, ip: str, port: int, dry_run: bool = True):
        self.station = station
        self.ip = ip
        self.port = port
        self.dry_run = dry_run
        self.robot = None            # đối tượng SDK thật (Robot.RPC)
        self.connected = False

    def connect(self) -> bool:
        if self.dry_run:
            log.info("[%s] DRY_RUN - bo qua ket noi robot %s", self.station, self.ip)
            self.connected = True
            return True
        try:
            # SDK fairino dat tay vao app/robot/sdk/ (gitignored). Xem sdk/README.md
            from app.robot.sdk import robot_sdk_core  # type: ignore
            self.robot = robot_sdk_core.RPC(self.ip)
            err, ver = self.robot.GetSDKVersion()       # lenh DOC de verify ket noi
            self.connected = (err == 0)
            log.info("[%s] %s ket noi %s (SDK %s)", self.station,
                     "OK" if self.connected else "FAIL", self.ip, ver)
            if self.connected:
                self.activate_gripper()                 # kích hoạt kẹp JODELL sau khi nối
        except Exception as e:  # noqa: BLE001
            self.connected = False
            log.error("[%s] loi ket noi %s: %s", self.station, self.ip, e)
        return self.connected

    # ---- KẸP: JODELL EPG40-050 (điện, RS485). Điều khiển qua ActGripper + MoveGripper ----
    #   (KHÔNG dùng SetToolDO — đó chỉ cho kẹp khí nén). Gripper cấu hình trên web pendant.
    def activate_gripper(self) -> bool:
        """ActGripper(index, 1) — kích hoạt kẹp 1 lần sau khi nối. Cần đã cấu hình ở pendant."""
        if self.dry_run:
            return True
        try:
            err, cfg = self.robot.GetGripperConfig()     # [number, company, device, softver]
            log.info("[%s] GripperConfig=%s (err=%s)", self.station, cfg, err)
            rc = self.robot.ActGripper(settings.GRIPPER_INDEX, 1)
            log.info("[%s] ActGripper(index=%s) rc=%s", self.station, settings.GRIPPER_INDEX, rc)
            return rc == 0
        except Exception as e:  # noqa: BLE001
            log.error("[%s] activate_gripper lỗi: %s", self.station, e)
            return False

    def set_gripper(self, close: bool) -> bool:
        """Đóng (kẹp tô) / mở (nhả) — MoveGripper theo % vị trí trong config. block=0 = chờ xong."""
        if self.dry_run:
            log.info("[%s] (dry) %s kẹp", self.station, "ĐÓNG" if close else "MỞ")
            return True
        pos = settings.GRIPPER_CLOSE_POS if close else settings.GRIPPER_OPEN_POS
        try:
            rc = self.robot.MoveGripper(
                settings.GRIPPER_INDEX, pos, settings.GRIPPER_VEL, settings.GRIPPER_FORCE,
                settings.GRIPPER_MAXTIME, 0, settings.GRIPPER_TYPE, 0, 0, 0)   # block=0: chờ xong
            log.info("[%s] MoveGripper %s pos=%s rc=%s",
                     self.station, "ĐÓNG" if close else "MỞ", pos, rc)
            return rc == 0
        except Exception as e:  # noqa: BLE001
            log.error("[%s] set_gripper lỗi: %s", self.station, e)
            return False

    # ---- thao tác cốt lõi: gắp tô ở lane (teaching point) → đặt lên khay ----
    _APPROACH_DZ    = 100.0       # mm nhấc/hạ THẲNG đứng quanh điểm gắp/đặt (chống đổ); override bằng "approach_dz" trong JSON

    @staticmethod
    def _lift(pose: list, dz: float) -> list:
        """Bản sao pose cartesian [x,y,z,rx,ry,rz] với Z (mm) +dz — điểm phía TRÊN để hạ/nhấc thẳng."""
        p = list(pose)
        p[2] += dz
        return p

    def _reachable_above(self, tcp: list, want_dz: float, label: str) -> tuple[list | None, float]:
        """Điểm approach CAO NHẤT mà IK giải được: thử want_dz rồi 60/40/25mm (chỉ các mức < want_dz).

        Điểm dạy sát mép tầm với thì cộng dz cứng sẽ vô nghiệm (S1_L2 +100 → rc=112, đo 13/08).
        Sàn 25mm: vẫn đủ đoạn hạ THẲNG đứng chống đổ tô. Không mức nào giải được → (None, 0)."""
        ladder = [want_dz] + [d for d in (60.0, 40.0, 25.0) if d < want_dz]
        for dz in ladder:
            cand = self._lift(tcp, dz)
            err, jnt = self.robot.GetInverseKin(0, list(cand), -1)
            if err == 0 and jnt is not None:
                if dz != want_dz:
                    log.warning("[%s] %s: hạ approach %.0f→%.0fmm (điểm sát mép tầm với — IK không giải được mức cao)",
                                self.station, label, want_dz, dz)
                return cand, dz
        log.error("[%s] ⛔ %s: IK vô nghiệm ở MỌI mức approach %s — điểm dạy ngoài/quá sát mép tầm với, cần dạy lại hoặc xê kệ vào gần đế.",
                  self.station, label, ladder)
        return None, 0.0

    def _resolve_point(self, pts: dict, name: str, kind: str = "LANE") -> str | None:
        """Khớp teaching point theo MÃ VỊ TRÍ (BE gửi: lane 'S1_L2', place 'PLACE_S1_2'):
        1. Exact match.
        2. Fallback: bất kỳ điểm cùng trạm ('S1_L*' / 'PLACE_S1_*') để test khỏi kẹt.
        3. None → caller báo lỗi.
        """
        if name in pts:
            return name                                  # 1. Exact

        if kind == "LANE":
            station = name.split("_", 1)[0]              # "S1_L2" -> "S1"
            head = f"{station}_L"
        else:
            head = "_".join(name.split("_")[:-1]) + "_"  # "PLACE_S1_2" -> "PLACE_S1_"

        alt = next((k for k in pts if k.startswith(head)), None)
        if alt:
            log.warning("[%s] '%s' chưa dạy → tạm dùng '%s' (fallback cùng trạm)",
                        self.station, name, alt)
        return alt                                       # None nếu không có


    def pick_and_place(self, dish: str, lane_point: str, place_point: str,
                       vel: float = 20.0, ovl: float = 40.0) -> bool:
        """Gắp tô ở `lane_point` (mã lane BE gửi, vd 'S1_L2') → đặt `place_point` ('PLACE_S1_2').

        Đọc pose (tcp) từ teaching_points.json (do teach_record.py lưu, key = mã vị trí).
        Gắp AN TOÀN: trên-lane → hạ thẳng → kẹp → nhấc thẳng → sang khay → hạ → nhả → rút.
        """
        if self.dry_run:
            log.info("[%s] (dry) gắp %s @%s → đặt @%s", self.station, dish, lane_point, place_point)
            return True
        try:
            from app.robot.teaching import load_points
            pts = load_points()

            # --- resolve tên lane (exact → fuzzy prefix bỏ dấu → fallback) ---
            resolved_lane = self._resolve_point(pts, lane_point, kind="LANE")
            if resolved_lane is None:
                log.error("[%s] không tìm được teaching point lane cho '%s'", self.station, lane_point)
                return False
            if resolved_lane != lane_point:
                log.warning("[%s] '%s' → dùng '%s' (fuzzy/fallback)", self.station, lane_point, resolved_lane)

            # --- resolve tên place (exact → fallback) ---
            resolved_place = self._resolve_point(pts, place_point, kind="PLACE")
            if resolved_place is None:
                log.error("[%s] không tìm được teaching point place cho '%s'", self.station, place_point)
                return False
            if resolved_place != place_point:
                log.warning("[%s] '%s' → dùng '%s' (fuzzy/fallback)", self.station, place_point, resolved_place)

            # tcp (cartesian [x,y,z,rx,ry,rz]) để hạ/nhấc THẲNG đứng — mấu chốt chống đổ
            lane_tcp  = pts[resolved_lane].get("tcp")
            place_tcp = pts[resolved_place].get("tcp")
            if lane_tcp is None or place_tcp is None:
                log.error("[%s] thiếu 'tcp' ở lane/place (dạy lại điểm có tcp mới gắp an toàn được)", self.station)
                return False

            dz_lane  = float(pts[resolved_lane].get("approach_dz", self._APPROACH_DZ))
            dz_place = float(pts[resolved_place].get("approach_dz", self._APPROACH_DZ))
            # APPROACH THÍCH ỨNG (13/08): điểm dạy có thể nằm SÁT MÉP tầm với (S1_L2: bán kính
            #   419mm, z=600 ≈ kịch trần 622mm FR3) → điểm dạy+dz cứng có thể VÔ NGHIỆM IK (rc=112).
            #   Thử dz từ cao xuống thấp, lấy mức CAO NHẤT giải được — khỏi dạy lại điểm.
            above_lane, used_lane = self._reachable_above(lane_tcp, dz_lane, "trên-lane " + resolved_lane)
            above_place, used_place = self._reachable_above(place_tcp, dz_place, "trên-khay " + resolved_place)
            if above_lane is None or above_place is None:
                return False

            # --- trình tự gắp/đặt AN TOÀN ---
            # Đoạn DÀI (tới lane / sang khay) = MOVEJ: đi theo khớp, tự lượn qua vùng đế —
            #   đường thẳng Cartesian dài bị controller từ chối rc=14 (quỹ đạo sát trục đế, đo 12/08).
            # Đoạn NGẮN hạ/nhấc THẲNG đứng = MOVEL: chống đổ tô (đã đo hop 40mm rc=0).
            steps = [
                ("GRIP",  0,           "⓪ mở kẹp sẵn sàng"),  # chuẩn hóa: ngón phải MỞ trước khi hạ (tránh cụng vành tô)
                ("MOVEJ", above_lane,  "① tới trên lane"),   # đoạn dài → theo khớp
                ("MOVEL", lane_tcp,    "② hạ xuống gắp"),     # hạ thẳng xuống điểm gắp
                ("GRIP",  1,           "③ đóng kẹp"),          # kẹp tô
                ("MOVEL", above_lane,  "④ nhấc lên"),          # nhấc thẳng lên (nhấc khỏi kệ)
                ("MOVEJ", above_place, "⑤ sang trên khay"),    # đoạn dài → theo khớp (đang cầm tô: giữ nguyên độ cao)
                ("MOVEL", place_tcp,   "⑥ hạ đặt"),            # hạ thẳng đặt xuống khay
                ("GRIP",  0,           "⑦ mở kẹp"),            # nhả tô
                ("MOVEL", above_place, "⑧ rút lên"),           # rút thẳng lên, sẵn cho món kế
            ]
            for kind, arg, desc in steps:
                if kind == "GRIP":
                    self.set_gripper(close=(arg == 1))         # 1=đóng(kẹp tô), 0=mở(nhả) — MoveGripper block=0 chờ xong
                    continue
                log.info("[%s] %s %s arg=%s vel=%s ovl=%s", self.station, kind, desc, arg, vel, ovl)
                if kind == "MOVEJ":
                    err_ik, jnt = self.robot.GetInverseKin(0, list(arg), -1)   # IK tham chiếu tư thế hiện tại → (err, [j1..j6])
                    if err_ik != 0 or jnt is None:
                        log.error("[%s] IK cho %s lỗi rc=%s", self.station, desc, err_ik)
                        return False
                    jnt = [float(x) for x in jnt]
                    ok_j, warns = self.check_joints(jnt)
                    for w in warns:
                        log.warning("[%s] %s: %s", self.station, desc, w)
                    if not ok_j:
                        log.error("[%s] ⛔ %s: IK vượt soft limit — dạy lại điểm.", self.station, desc)
                        return False
                    rc = self.robot.MoveJ(jnt, tool=0, user=0, vel=vel, ovl=ovl)
                else:
                    rc = self.robot.MoveL(arg, tool=0, user=0, vel=vel, ovl=ovl)
                if rc != 0:
                    log.error("[%s] %s %s lỗi rc=%s", self.station, kind, desc, rc)
                    self._log_error_state(f"{kind} {desc} rc={rc}")
                    return False

            log.info("[%s] pick_and_place '%s' xong", self.station, dish)
            return True
        except Exception as e:  # noqa: BLE001
            log.exception("[%s] lỗi pick_and_place: %s", self.station, e)  # log.exception = kèm full traceback
            return False

    # ---- TEST ĐẦU: cú move an toàn (xoay cổ tay +10° rồi về) — KHÔNG cần teaching point ----
    def demo_safe_move(self) -> bool:
        """Chứng minh BE -> robot: xoay khớp 6 (+10°, vel 15, ovl 30%) rồi về. Như test_move.py."""
        if self.dry_run:
            log.info("[%s] (dry) DEMO MOVE - xoay co tay +10 do roi ve", self.station)
            return True
        if self.robot is None:
            log.error("[%s] chua ket noi robot -> khong demo move duoc", self.station)
            return False
        try:
            r = self.robot
            log.info("[%s] demo: Mode(0)...", self.station)
            rc = r.Mode(0); log.info("[%s] Mode -> %s", self.station, rc); time.sleep(0.5)
            log.info("[%s] demo: RobotEnable(1)...", self.station)
            rc = r.RobotEnable(1); log.info("[%s] RobotEnable -> %s", self.station, rc); time.sleep(1.0)
            log.info("[%s] demo: GetActualJointPosDegree...", self.station)
            err, home = r.GetActualJointPosDegree()
            log.info("[%s] joints err=%s home=%s", self.station, err, home)
            if err != 0:
                log.error("[%s] khong doc duoc goc khop (err=%s)", self.station, err)
                return False
            home = list(home)
            VEL, OVL = 30.0, 60.0

            def mv(name, offs):
                tgt = [home[i] + offs[i] for i in range(6)]
                log.info("[%s] MoveJ -> %s (vel%s ovl%s)", self.station, name, VEL, OVL)
                rc = r.MoveJ(tgt, tool=0, user=0, vel=VEL, ovl=OVL)
                log.info("[%s]   %s -> %s", self.station, name, rc); time.sleep(0.4)

            # vẫy NHIỀU KHỚP trái -> phải -> về (dễ nhận biết)
            mv("trai", [+15, +10, -10, +30, -30, +60])
            mv("phai", [-15, -10, +10, -30, +30, -60])
            log.info("[%s] MoveJ -> HOME", self.station)
            rc = r.MoveJ(home, tool=0, user=0, vel=VEL, ovl=OVL)
            log.info("[%s] HOME -> %s", self.station, rc)
            log.info("[%s] DEMO MOVE xong (arm da nhan tin hieu tu BE).", self.station)
            return True
        except Exception as e:  # noqa: BLE001
            log.error("[%s] loi demo_safe_move: %s", self.station, e)
            return False

    # ---- KIỂM TRA VÙNG AN TOÀN (soft limit khớp) ----
    def get_soft_limits(self):
        """Đọc soft limit khớp thật của robot -> [(min,max)]×6 (độ). Cache lại."""
        cached = getattr(self, "_limits", "unset")
        if cached != "unset":
            return cached
        self._limits = None
        if not self.dry_run and self.robot is not None:
            try:
                err, v = self.robot.GetJointSoftLimitDeg()   # [j1min,j1max,...,j6max]
                if err == 0 and v:
                    self._limits = [(v[i * 2], v[i * 2 + 1]) for i in range(6)]
                    log.info("[%s] soft limit khớp: %s", self.station,
                             [f"J{i+1}[{lo:.0f},{hi:.0f}]" for i, (lo, hi) in enumerate(self._limits)])
            except Exception as e:  # noqa: BLE001
                log.warning("[%s] đọc soft limit lỗi: %s", self.station, e)
        return self._limits

    def check_joints(self, joints_deg, margin: float = 3.0):
        """Trả (an_toàn, [cảnh báo]). margin = lề (độ) cách giới hạn coi là 'sát'."""
        lims = self.get_soft_limits()
        if not lims:
            return True, []                # không đọc được limit -> bỏ qua check
        warns, safe = [], True
        for i, (j, (lo, hi)) in enumerate(zip(joints_deg, lims), start=1):
            if j < lo or j > hi:
                warns.append(f"J{i}={j:.1f}° VƯỢT [{lo:.0f},{hi:.0f}]"); safe = False
            elif j < lo + margin or j > hi - margin:
                warns.append(f"J{i}={j:.1f}° SÁT giới hạn [{lo:.0f},{hi:.0f}]")
        return safe, warns

    # ---- gắp/đặt bằng TEACHING POINT (đã dạy bằng teach_record.py) ----
    def move_to_point(self, name: str, vel: float = 20.0, ovl: float = 40.0) -> bool:
        """MoveJ tới góc khớp của teaching point `name` (chặn nếu vượt soft limit)."""
        from app.robot.teaching import joints
        j = joints(name)
        if j is None:
            log.error("[%s] không có teaching point '%s' (dạy bằng teach_record.py trước)", self.station, name)
            return False
        ok, warns = self.check_joints(j)
        for w in warns:
            log.warning("[%s] điểm '%s': %s", self.station, name, w)
        if not ok:
            log.error("[%s] ⛔ BỎ QUA '%s' — VƯỢT vùng an toàn → dạy lại điểm này.", self.station, name)
            return False
        rc = self.robot.MoveJ(j, tool=0, user=0, vel=vel, ovl=ovl)
        log.info("[%s] MoveJ -> %s : %s", self.station, name, rc)
        if rc != 0:
            self._log_error_state(f"MoveJ '{name}' rc={rc}")
        return rc == 0

    def _log_error_state(self, context: str) -> None:
        """Đọc mã lỗi controller NGAY SAU một lệnh fail — rc (vd 14) chỉ là 'từ chối'
        chung chung, lý do thật nằm trong GetRobotErrorCode tại đúng khoảnh khắc đó
        (15/08: rc=14 buổi sáng không truy được vì không ai đọc, restart xả mất)."""
        try:
            _, codes = self.robot.GetRobotErrorCode()
            log.error("[%s] ⚠ %s — GetRobotErrorCode=%s (main, sub)", self.station, context, codes)
        except Exception as e:  # noqa: BLE001
            log.error("[%s] ⚠ %s — đọc GetRobotErrorCode cũng lỗi: %s", self.station, context, e)

    def run_pick_place(self, lane: str = "LANE", place: str = "TRAY",
                       home: str = "HOME", vel: float = 15.0, ovl: float = 30.0) -> bool:
        """Chu trình gắp/đặt 3 độ cao bằng teaching point. CHƯA gripper → bỏ đóng/mở kẹp.

        Trình tự: HOME → LANE_UP → LANE → LANE_UP → TRAY_UP → TRAY → TRAY_UP → HOME.
        """
        if self.dry_run or self.robot is None:
            log.info("[%s] (dry) run_pick_place %s->%s", self.station, lane, place)
            return True
        self.robot.Mode(0); time.sleep(0.3)
        self.robot.RobotEnable(1); time.sleep(0.8)
        seq = [home, f"{lane}_UP", lane, f"{lane}_UP", f"{place}_UP", place, f"{place}_UP", home]
        for name in seq:
            if not self.move_to_point(name, vel, ovl):
                return False
            time.sleep(0.2)
            # TODO(gripper): tới `lane` → set_gripper(close=True); tới `place` → set_gripper(close=False)
        log.info("[%s] run_pick_place xong.", self.station)
        return True

    def wake(self) -> None:
        """Đánh thức tay: xóa lỗi reset-được -> Mode auto -> enable.
        ⚠️ E-stop phải được NHẢ nút vật lý TRƯỚC thì ResetAllError mới xóa được lỗi."""
        if self.dry_run or self.robot is None:
            return
        rc_reset = self.robot.ResetAllError()      # xóa lỗi reset-được (sau khi nhả E-stop)
        _, codes = self.robot.GetRobotErrorCode()  # [main, sub] để soi nếu vẫn kẹt
        rc_mode = self.robot.Mode(0); time.sleep(0.3)  # auto mode để MoveJ/MoveL — rc phải được log (15/08: fail im lặng thì không ai hay)
        rc_en = self.robot.RobotEnable(1); time.sleep(0.8)
        log.info("[%s] wake: ResetAllError=%s errorCode=%s Mode(0)=%s RobotEnable=%s",
                 self.station, rc_reset, codes, rc_mode, rc_en)

    def run_sequence(self, names: list[str], vel: float = 15.0, ovl: float = 30.0) -> bool:
        """Chạy MoveJ lần lượt qua danh sách teaching point (tên tuỳ ý).

        Tự KHÔI PHỤC sau E-stop/lỗi: xóa lỗi reset-được -> Mode auto -> enable.
        ⚠️ E-stop phải được NHẢ nút vật lý TRƯỚC thì ResetAllError mới xóa được lỗi.
        """
        if self.dry_run or self.robot is None:
            log.info("[%s] (dry) run_sequence %s", self.station, names)
            return True
        self.wake()
        for name in names:
            if not self.move_to_point(name, vel, ovl):
                return False
            time.sleep(0.2)
        log.info("[%s] run_sequence xong.", self.station)
        return True

    def get_state(self) -> dict:
        if self.dry_run or not self.robot:
            return {"station": self.station, "connected": self.connected, "dry_run": self.dry_run}
        err, joints = self.robot.GetActualJointPosDegree()
        return {"station": self.station, "connected": True,
                "joints": joints if err == 0 else None}
