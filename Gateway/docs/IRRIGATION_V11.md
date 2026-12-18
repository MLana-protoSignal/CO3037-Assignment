# v1.1 — Công thức tính thời gian tưới và nâng cấp

## 1. Công thức
Nguồn: Công thức tính thời gian tưới.docx của nhóm (bản gốc kèm trong thư mục docs). Với p = P(y=1) của LightGBM: f(p)=0 nếu p <= 0.5, nếu p > 0.5 thì f(p)=(p-0.5)*k, mặc định k=0.1. V=S*h*f(p) (lít), t=V/Q (giây), S dm², h dm, Q L/s. 1 dm³=1 L. Giả định nhãn 1 là cần tưới phải được nhóm xác nhận trước commissioning. Mô hình chỉ phân loại, t là công thức thực nghiệm, không phải dự đoán hồi quy được huấn luyện. Không dùng xác suất như phép đo độ thiếu nước đã hiệu chuẩn.

Ví dụ S=25 dm², h=2 dm, Q=0.05 L/s (3 L/phút), k=0.1, p=0.9: V=2 L, t=40 s. Cap mỗi pulse 15 s → 15 + 15 + 10 s nếu mọi điều kiện vẫn đạt. Mỗi kế hoạch làm tròn xuống giây, tối đa quota giờ cấu hình; phần đã cấp lệnh trừ khỏi ngân sách ngay, không cộng lại nếu ACK mất. Kế hoạch không lưu qua reboot; OFF mặc định. Quota giờ vẫn lưu bền vững; một lượt không được cấp nếu không đủ quota. Không hứa tưới đủ 40 s nếu safety chặn. `remaining` là số giây chưa cấp lệnh, không phải số giây bơm thực sự hoạt động.

## 2. Điều khiển nhiều đợt
Khi AUTO, sau mẫu mới hợp lệ, kiểm tra AI và safety, tính kế hoạch nếu chưa có thời gian còn lại. Mỗi đợt truyền PUMP_ON với duration_sec=min(remaining,max_pump_duration_sec). Không phát trước cả loạt lệnh. Chờ trạng thái OFF do thiết bị báo, không còn pending ACK, max(min_rest_sec,soak_time_sec) đã qua, và mẫu mới tiếp tục báo cần tưới; chỉ sau đó mới cấp đợt sau. Mẫu giữa chu kỳ không làm tăng ngân sách đang có. Khi p<=0.5 hoặc đạt target, dừng/hủy. OFF, E-stop, đổi mode/profile/formula, mất link, lỗi, train fail hoặc reboot hủy kế hoạch; không tự nối lại. Khi đã hết ngân sách, mẫu mới sau cooldown có thể mở kế hoạch mới nếu còn cần nước và quota cho phép. Không giữ lịch phát ON theo wall clock hoặc gửi lệnh pending khi reconnect.

## 3. Cấu hình
Trong mỗi zone của `config/gateway.yaml` / `config/demo.yaml`:
```yaml
irrigation_formula:
  area_dm2: 25.0
  depth_dm: 2.0
  flow_rate_lps: 0.05
  coefficient: 0.1
max_pump_duration_sec: 15
```
Xóa `pulse_duration_sec` cũ, thay bằng block trên. Safety limits khác giữ nguyên. Giới hạn đầu vào phần mềm (không phải khuyến nghị nông nghiệp): S 0.01–100000 dm², h 0.01–100 dm, Q 0.0001–1000 L/s, k 0–0.2, chỉ số hữu hạn; k=0 vô hiệu tưới theo công thức. Các số YAML chỉ để minh họa. Đo Q thực tại áp lực/ống thực; chuyển từ L/phút sang L/s bằng chia 60. Tính chiều dài, rộng, độ sâu cùng dm. Giữ `commissioned:false` cho mọi vùng chưa hiệu chuẩn. `probability_threshold: 0.5` và `irrigation_label: 1` bắt buộc trong v1.1. MANUAL vẫn nhập thời gian trực tiếp, tất cả safety cũ áp dụng.

Nạp công thức trên dashboard Local hoặc CoreIoT, sửa và lưu, rồi kiểm tra ACK OFF trước khi bật lại. Công thức và hồ sơ cây dùng chung revision và bản ghi SQLite. Với dữ liệu v1.0, gateway lấy công thức từ YAML nếu SQLite chưa có. Sau khi lưu qua dashboard, giá trị SQLite được ưu tiên.

## 4. Nâng cấp v1.0 trên Windows
1. OFF từng zone, xác nhận OFF thật, dừng/ ngắt nguồn máy bơm và dừng host bridge/simulator; không dùng thiết bị thật trong quá trình nâng cấp.
2. Dừng stack bằng scripts/stop.ps1; backup `.env`, `secrets/`, config đã sửa, dataset, export dashboard/rules, SQLite và PostgreSQL volume theo docs/SECURITY.md. Không `down -v`.
3. Giải nén ZIP mới ra thư mục tạm. Chép source v1.1 vào thư mục dự án cũ để giữ Compose project/volume, giữ nguyên `.env` và `secrets/`. Không ghi đè dataset riêng của bạn. Merge cấu hình cũ vào YAML mới, thêm formula từng zone, threshold 0.5, label 1, giữ commissioned false cho vùng chưa xác nhận. Không dùng nguyên YAML 1.0.
4. Mở PowerShell tại thư mục chính. Chạy:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
.\scripts\start.ps1
```
Không chạy INSTALL_TB trên database đã tồn tại. Nếu mới cài từ đầu dùng README.
5. Provision dashboard mới cho từng nền tảng đang sử dụng (Local / CoreIoT / TB Cloud). Ví dụ:
```powershell
.\.venv\Scripts\python.exe scripts/provision_platform.py --target local
.\.venv\Scripts\python.exe scripts/provision_platform.py --target coreiot --url https://YOUR-COREIOT-HOST
```
Thay host thật, không chạy placeholder. Có thể cập nhật dashboard cũ bằng --dashboard-id sau backup hoặc dùng widget manual. Sau khi provisioning token thay đổi, `docker compose up -d --force-recreate gateway`. Không chia sẻ secret vào version control. 
6. Kiểm thử trong chế độ simulator theo README và TEST_PLAN.md. Kiểm tra config revision, công thức, split pulse, hủy plan, quota, cấp quyền UI và kết nối thực. Chỉ sau khi thử tải giả, xác nhận nhãn, đo Q, kiểm tra timer/relay/độ ẩm và interlock phần cứng mới commissioning.

Rollback: dừng bơm/stack, khôi phục source/config/DB backup tương thích v1.0, giữ OFF; không chạy v1.0 trực tiếp với config record v1.1 nếu không kiểm tra migration ngược. 
