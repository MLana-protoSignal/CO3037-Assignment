# Widget Hotfix 2 (Gateway v1.1)

Bản vá khoanh vùng lỗi đọc `keys`: bỏ biểu đồ native được tạo bằng cấu hình `settings: {}` khỏi script provisioning. Giữ panel RPC và chức năng lịch sử 40 mẫu. Dùng FQN mới, tạo dashboard mới để tránh dùng nhầm bản cũ. Chưa xác nhận nguyên nhân chính xác nếu không có stack trace và chưa chạy trên ThingsBoard thực tế.

1. Ngắt nguồn bơm, sao lưu các file được thay thế. Giải nén ZIP vào thư mục gốc project, ghi đè.
2. PowerShell: ` .\.venv\Scripts\python.exe scripts/provision_platform.py --target local` (không dùng --dashboard-id).
3. Đăng nhập Tenant Admin. Mở URL dashboard mới được in ra, Ctrl+F5.
4. Nếu panel hoạt động, thêm Charts > Time series chart qua UI, datasource chọn device tương ứng, keys temperature, air_humidity, soil_moisture. Không cần xóa dữ liệu hoặc cài lại Docker.
5. Nếu vẫn lỗi, gửi stack trace Console F12 và ảnh toàn dashboard mới. Không gửi token/secret.

Kiểm thử: 5 test assets PASS; node --check widget.js PASS. Chưa kiểm thử render hoặc RPC trên ThingsBoard thật.
