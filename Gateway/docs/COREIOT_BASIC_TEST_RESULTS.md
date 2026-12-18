# Historical results (MQTT Basic TLS-only build)

> These results reflect the prior build. The current TCP/1883 build supersedes the TLS-required assumption. See `docs/COREIOT_TCP_1883_TEST_RESULTS.md`.

# Kết quả kiểm thử CoreIoT MQTT Basic

- Ngày: 2026-11-22
- Chạy: `pytest -q --disable-warnings --maxfail=1`
- Kết quả: **58 passed** (53 baseline + 5 tests CoreIoT Basic)
- Các bài kiểm thử mới: env naming, yêu cầu TLS và đúng auth_type, setup secrets idempotent, routing credentials theo từng platform/zone (mock transport), Docker Compose mounts.
- Cú pháp Python kiểm tra bằng `compileall`; JSON và YAML đọc thành công.
- Đây là test ở tầng ứng dụng **không thực hiện kết nối thật đến MQTT CoreIoT**. `paho-mqtt` chưa có trong runtime kiểm thử; test giao tiếp sử dụng fake transport có kiểm tra tham số. Docker Engine, Windows, UART, CoreIoT broker và widget trên instance thực chưa được xác nhận.
- Bản phát hành này kết hợp nội dung `Gateway_v1.1_Widget_Hotfix_2.zip` vào project để giữ các chỉnh sửa Dashboard.
