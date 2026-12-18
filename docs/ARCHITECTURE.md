# Thiết kế phần mềm và vận hành

## Modules và concurrency

- `gateway/protocol.py`: schema validation, IDs, JSON giới hạn, timestamps, command TTL.
- `gateway/mqtt.py`: Paho MQTT v2, TLS broker, reconnect. Transport callback đưa vào queue hữu hạn; gateway main xử lý telemetry và tick safety. Broker không nhận public traffic, ACL theo role.
- `gateway/core.py`: state machine từng zone dưới RLock; Condition cho RPC READ chờ dữ liệu mà không chặn nhận UART. Đọc tất cả gửi đồng thời rồi chờ deadline chung. Cloud callback dùng worker pool giới hạn, STOP/E-stop đi đường ưu tiên. `gateway/platform.py`: mỗi zone/destination là MQTT client riêng, outbox flush riêng; không block AI/automation khi Cloud mất mạng.
- `ai/engine.py`: worker train, lock swap model nguyên tử; prediction dùng pipeline thống nhất, model in RAM. CV stratified 5 folds (không phải independent field test), precision/recall/F1 ở ngưỡng xác suất config. Chỉ cho READY khi gate đạt, lưu SHA256 CSV và metadata vào history. Model không được phục hồi từ pickle khi fail.
- `gateway/storage.py`: SQLite WAL + transaction, persistent config CAS từ core, dedup seq và RPC nonce, history, quota theo giờ, bounded outbox per destination. Khi vượt cap xóa bản ghi ưu tiên thấp/cũ trước; meta `outbox_dropped` đếm mất dữ liệu. Không bảo đảm không mất bất kỳ sample nào nếu mất mạng quá lâu hoặc disk full; backpressure/monitoring cần trong production.
- `serial_bridge/transport.py`: host session đổi khi COM/MQTT reconnect, command TTL check/dedup; `bridge.py` split line có giới hạn, không persist command; `simulator/device.py` kiểm tra cùng MQTT + frame schema, emulates timing và actuator ACK.

## Zone state và điều khiển

```text
BOOT → OFF + PUMP_OFF → ACK OFF + telemetry hợp lệ → được arm thủ công
                       │
                     OFF ↔ MANUAL / AUTO (chỉ khi đủ điều kiện)
                              │
                 sample → AI predict → safety checks → PUMP_ON(duration)
                              │            │
                      target reached      ACK timeout/invalid/offline
                              │            │
                      STOP + cooldown     OFF + fault latch / reset
```

`PUMP_ON` luôn an toàn theo mode, commissioned flag, bridge + node online, sample fresh, state pump OFF xác nhận, no pending, estop false, no fault, giới hạn wet, max duration và hourly budget. Manual không bypass safety. Không tự arm lại sau reboot, offline, profile update, retrain. Stop có ưu tiên; emergency latch được lưu SQLite; reset trên local yêu cầu xác nhận OFF và giữ chế độ OFF. `PUMP_OFF` tắt best-effort, actual state cần ACK. Mất link hiển thị unknown, firmware timer giới hạn độc lập. Khi AUTO gặp AI input lạ → fault, giữ OFF. Nếu AI training fail, chỉ manual có thể được arm nếu các điều kiện đã đạt. Không threshold fallback tự bật.

Điều khiển v1.1 tính ngân sách giây từ xác suất LightGBM và S, h, Q, k theo DOCX, chia thành pulse giới hạn, tiếp tục chỉ sau OFF xác nhận và data tươi sau max(min_rest, soak_time). Mẫu mới có thể hủy ngân sách nhưng không tăng ngân sách đang chạy. Độ ẩm mục tiêu/giới hạn trong YAML chỉ là initial design, không phải đặc tính từng cây. Không có phép đo lưu lượng/chất lượng tưới hay hard interlock do firmware chưa có. Nếu bơm điện AC, sử dụng phần cứng đóng ngắt và bảo vệ được đánh giá đúng tải bởi người có chuyên môn, không nối trực tiếp ESP32.

## Cấu hình và sync

Gateway SQLite là source of truth: mọi thay đổi profile qua RPC gửi revision hiện tại, kiểm tra giá trị dataset (cả tổ hợp), lưu revision tăng, OFF, publish client attributes sang tất cả platform. Không subscribe shared attributes để tránh overwrites/replay. UI dùng getOptions + setPlantProfile. Xung đột trả revision hiện tại; operator nạp lại rồi chỉnh, không silently last-write-wins. Khi platform reconnect republish config authoritative. Per-destination queue, local sample every time, cloud snapshot interval + immediate event/read. Priority event > routine. Retries at-least-once; timestamp giúp historical telemetry không thành current state khi đến trễ (native behavior còn phụ thuộc server rule chain). PUBACK không xác minh application-level storage. Không gửi command qua outbox.

## Phạm vi không triển khai tự động

- Firmware và kết nối ESP-NOW thật; protocol/commissioning checklist là giao diện bàn giao. Không hardcode pin YoloUNO hoặc relay active-level khi chưa biết wiring.
- Native alarms và user-role provisioning cần quản trị viên cấu hình theo platform version, widget source/provision script đi kèm; chưa có instance/token thật để thử. Remote VPN cài riêng.
- Không có mô hình dự đoán số giây tưới học từ dữ liệu, chỉ binary classification + công thức thực nghiệm + pulse. Không thêm dữ liệu từ sensor vào training nếu thiếu nhãn.
- Không phải platform multi-tenant: readAllSensors yêu cầu người dùng được quyền với tất cả zone. Với nhiều khách hàng độc lập cần thêm identity/authorization tại gateway.
- Không chứng nhận an toàn chức năng hoặc security audit. Windows PC cần được cấu hình tránh sleep khi vận hành, firmware vẫn phải fail-safe nếu PC sập.
