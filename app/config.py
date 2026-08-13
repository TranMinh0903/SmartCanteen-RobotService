"""Cấu hình service — đọc từ .env (KHÔNG hardcode IP/secret)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DRY_RUN: bool = True

    # TEST ĐẦU: nhận ReceiveJob -> chỉ làm 1 cú MOVE AN TOÀN trên S1 (xoay cổ tay),
    # BỎ QUA pick_and_place (chưa cần teaching point/gripper). Tắt khi vào luồng thật.
    FIRST_TEST_DEMO_MOVE: bool = True
    DEMO_STATION: str = "S1"

    # 3 cánh tay — mỗi con 1 IP riêng
    ARM_S1_IP: str = "192.168.58.2"
    ARM_S2_IP: str = "192.168.58.3"
    ARM_S3_IP: str = "192.168.58.4"
    ARM_RPC_PORT: int = 20003

    ARM_S1_CATEGORY: str = "COM"
    ARM_S2_CATEGORY: str = "MAN"
    ARM_S3_CATEGORY: str = "CANH"

    BACKEND_HUB_URL: str = ""
    BACKEND_TOKEN: str = ""

    SERVICE_HOST: str = "0.0.0.0"
    SERVICE_PORT: int = 8000

    YOLO_MODEL_PATH: str = "models/food_v1.pt"
    QR_VERIFY_ENABLED: bool = True

    # Option B: đầu quy trình, edge QUÉT mã khay vật lý rồi gọi bind-tray.
    # DRY_RUN (không camera) -> trả mã này (phải là 1 Tray ĐÃ đăng ký trên BE, vd "MINH001").
    MOCK_TRAY_CODE: str = ""

    # GĐ4: /arm/play GẮP THẬT (pick_and_place + kẹp) thay vì chỉ MoveJ "múa" (run_sequence).
    # Bật SAU KHI test_gripper.py pass + chỉnh OPEN/CLOSE_POS vừa tô. Lượt đầu chạy chậm ?vel=15.
    ARM_PLAY_GRIP: bool = False

    # ===== Gripper JODELL EPG40-050 (kẹp điện song song, RS485) — điều khiển qua MoveGripper =====
    # ⚠ Gripper phải được CẤU HÌNH TRƯỚC trên web pendant FAIRINO (nó gán "index").
    #   pos/vel/force = % [0-100]. Chiều MỞ/ĐÓNG và số % tuỳ gripper -> VERIFY bằng test_gripper.py.
    GRIPPER_INDEX: int = 1        # số hiệu gripper (xem GetGripperConfig / pendant)
    # ⚠️ EPG40-050 qua driver ERG: thang vị trí NGƯỢC trực giác — 0 = MỞ HẾT, 100 = ĐÓNG HẾT
    # (đo thực tế 12/08 + khớp manual JODELL: thanh ghi vị trí 0x00=mở, 0xFF=đóng)
    GRIPPER_OPEN_POS: int = 0     # % vị trí MỞ (nhả tô)
    GRIPPER_CLOSE_POS: int = 90   # % ĐÓNG — ĐO bằng teach_gripper.py 12/08 (tô dừng ngón ở 90%, lực 30%, user chốt giữ nguyên)
    GRIPPER_VEL: int = 50         # % tốc độ đóng/mở
    GRIPPER_FORCE: int = 40       # % lực kẹp (đừng quá mạnh làm vỡ/méo tô)
    GRIPPER_TYPE: int = 0         # 0 = kẹp song song (EPG40 là parallel); 1 = kẹp xoay
    GRIPPER_MAXTIME: int = 10000  # ms chờ tối đa 1 lần đóng/mở

    # --- Camera (webcam HIKVISION đọc dotcode/QR nắp hộp) ---
    CAM_BACKEND: str = "msmf"      # msmf (HIKVISION 720p OK) | dshow | any
    CAM_INTAKE_INDEX: int = 1      # webcam top-down đọc nắp hộp (chạy test_camera.py --list để biết index)
    CAM_WIDTH: int = 1280
    CAM_HEIGHT: int = 720

    # Loại mã trên nắp hộp: qr | datamatrix | both (đọc cả hai).
    # Data Matrix cần pylibdmtx (+ setuptools<74 trên Python 3.12).
    CODE_KIND: str = "both"
    CODE_DM_TIMEOUT_MS: int = 600   # ngân sách decode DM mỗi khung. ĐO 13/08 trên khung THẬT
                                    # (3 mã, hơi nghiêng/mờ): 300ms chỉ bắt 2/3; 600ms + decode
                                    # bản thu 0.5 (codes._DM_DOWNSCALE_W) = 3/3 mọi khung.

    # Webcam QUÉT LẶP: khi đọc mã khay/chén, thử liên tục tối đa N giây tới khi decode được
    # (để KỊP đưa mã vào cam — robot đặt hoặc người cầm mã lúc test). 0 = chụp 1 khung như cũ.
    SCAN_WINDOW_SEC: float = 15.0

    # ===== VERIFY theo MÔ HÌNH B (cam cố định top-down trên khay) =====
    # Mã KHAY có prefix riêng để TÁCH khỏi mã món (ca "2 mã khay" + tránh nhầm mã món↔khay).
    TRAY_CODE_PREFIX: str = "TRAY-"
    # Đồng thuận: 1 "ảnh chụp" khay = đọc nhiều khung, chỉ tin mã xuất hiện ĐỦ số khung này
    # (chống lóa/chập chờn — 1 khung đọc được chưa chắc đúng).
    CONSENSUS_FRAMES: int = 3
    SNAPSHOT_TIMEOUT_SEC: float = 8.0     # tối đa gom khung cho 1 ảnh chụp (tay robot có thể che)
    # Sau khi đặt: chờ mã MỚI (đúng món) xuất hiện trên khay tối đa bao lâu (robot rút tay / người đưa mã).
    PLACE_VERIFY_SEC: float = 15.0
    # Số lần THỬ LẠI 1 món khi verify sai/thiếu trước khi GIỮ-STAFF (retry rồi giữ cho staff).
    PICK_RETRY_MAX: int = 2
    # Chờ KHAY xuất hiện trước cam lúc bind (khay không phải lúc nào cũng sẵn) — timeout → GIỮ-STAFF.
    TRAY_WAIT_SEC: float = 30.0

    @property
    def arms(self) -> dict[str, dict]:
        """Map trạm → {ip, category}."""
        return {
            "S1": {"ip": self.ARM_S1_IP, "category": self.ARM_S1_CATEGORY},
            "S2": {"ip": self.ARM_S2_IP, "category": self.ARM_S2_CATEGORY},
            "S3": {"ip": self.ARM_S3_IP, "category": self.ARM_S3_CATEGORY},
        }


settings = Settings()
