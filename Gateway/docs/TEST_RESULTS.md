# Kết quả kiểm thử khi bàn giao

## Môi trường thực tế đã sử dụng

Linux container, Python 3.13.5, LightGBM 4.6.0, pandas 2.2.3, scikit-learn 1.8.0, NumPy 2.3.5, pytest 9.0.2, cryptography 46.0.4. Docker/Windows/COM/ESP32 và máy chủ ThingsBoard/CoreIoT thực chưa được chạy trong lần cập nhật này; môi trường mục tiêu được pin trong requirements.txt. Các bài thử dùng simulator in-process, không phải MQTT end-to-end.

## Kết quả đã chạy

- `python -m pytest -q --disable-warnings`: **53 passed** (xem `pytest-output.txt`). Gồm protocol, state machine, simulated nodes in-process, ACK timeout, read-on-demand + AUTO, read-all partial, node reboot, offline, replay/TTL, configuration CAS, persisted E-stop/hourly quota, outbox độc lập, AI training failure/manual, real model inference + simulated actuator, TLS certificate generation/signature, widget JSON generation, compose port/security defaults, công thức biên và input lỗi, split 15+15+10, cooldown + sample mới, hủy ngân sách, quota, xác thực và revision Local/CoreIoT, migration SQLite v1.0, secret setup và widget asset đồng nhất.
- `python scripts/check_ai.py --output docs/ai-evaluation.json`: thành công, model READY. Đây là cùng engine dùng khi Gateway start. Dữ liệu gốc và bốn Python scripts trong archive byte-for-byte khớp file nhập ban đầu.
- `python -m compileall -q gateway ai simulator serial_bridge scripts tests`: thành công.
- `node --check thingsboard/widget.js`: thành công (cú pháp JS, không chạy Angular/ThingsBoard).
- `sh -n mosquitto/start.sh`: thành công (cú pháp shell, không chạy broker).
- YAML/JSON parse thành công; kiểm tra archive sau đóng gói.

## Dữ liệu và kết quả LightGBM

| Metric | Giá trị |
|---|---:|
| CSV rows | 16411 |
| Label 0 | 9062 |
| Label 1 | 6227 |
| Label 2 (ignored) | 1122 |
| Missing values | 0 |
| Binary rows before dedup | 15289 |
| Binary rows after dedup | 15161 |
| CV folds | 5 |
| Operational probability threshold | > 0.5 |
| Accuracy mean | 0.997691401618 |
| Precision mean | 0.994573628655 |
| Recall mean | 0.999839357430 |
| F1 mean | 0.997198106550 |

Các số đo là trung bình stratified CV trên CSV được cung cấp, tính với giả định **1 = tưới** và quyết định ở ngưỡng > 0.5. Không có independent held-out field dataset; duplicate trùng toàn bộ feature/label đã bỏ nhưng mẫu gần nhau hoặc cùng nguồn vẫn có thể làm kết quả cao. Không khẳng định năng lực ngoài thực tế; độ ẩm đất phải được hiệu chuẩn cùng thang đo, label 0/1 xác nhận, đánh giá thực nghiệm trước khi bật `commissioned:true`. `ai-evaluation.json` chứa SHA256 CSV, categories, ranges, metrics và timestamp của lần chạy này.

## Chưa kiểm thử trực tiếp

- `docker compose config` bằng Docker CLI, pull/build/up containers, initialize PostgreSQL/TB, MQTT TLS handshake + ACL thực, RPC qua Paho, loss/reconnect end-to-end, widget render và native chart/alarms/notification trên TB CE và CoreIoT.
- Firmware Master/Sub-Node, ESP-NOW pairing/TTL/ACK/timer, UART COM trên Windows, physical pump, remote VPN. Xem checklist I01–I20 và commissioning trong TEST_PLAN.md. Native alerts, platform permission, endpoint TLS và VPN cần setup tại nơi triển khai.

Không xem unit tests là chứng nhận hệ thống bơm. Kiểm thử mô phỏng đầy đủ trên Windows, sau đó tải giả, rồi mới thử thiết bị thật có giám sát.
