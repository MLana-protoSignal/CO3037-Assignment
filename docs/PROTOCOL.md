# Protocol v1: firmware ↔ Gateway

## 1. UART

USB COM, 115200 baud mặc định, 8N1, UTF-8, mỗi object JSON một dòng kết thúc `\n` (NDJSON), CRLF được chấp nhận. Gói firmware nên ≤ 3072 byte để còn chỗ cho envelope; giới hạn parser 4096 byte. Không ghi log tự do chung với stream JSON; debug dùng port khác hoặc frame `error`. Master parse JSON lệnh, chọn MAC đã đăng ký, gửi ESP-NOW unicast và chuyển phản hồi của Sub-Node lên UART. Không giữ backlog telemetry qua reconnect; chỉ báo samples mới. Cẩn thận DHT20 có thời gian chuyển đổi; request phải start conversion mới, không gửi cached value hoặc poll quá nhanh. Nếu không đọc được sensor trả error, tuyệt đối không giả giá trị 0.

Mỗi frame từ Sub-Node gồm `version` số nguyên 1; `type`; `node_id` (ID đã cấu hình); `boot_id` chuỗi random mới mỗi reboot (không tái sử dụng); `seq` đếm tăng **cho tất cả loại frame** trong mỗi boot, không reset giữa các loại. `node_id`, `boot_id`, `request_id`, `command_id` tối đa 80 ký tự `[A-Za-z0-9_-]`. Không gửi seq ngoài 0..2^53-1. Node ID gắn cố định MAC/peer để tránh giả mạo. Gateway từ chối seq không tăng, frame trùng, boot cũ trong cùng runtime, frame lỗi.

## 2. Frames từ Node

Telemetry định kỳ:

```json
{"version":1,"type":"telemetry","node_id":"node_01","boot_id":"boot_a18","seq":22,"data":{"temperature":30.5,"air_humidity":68.2,"soil_moisture":28.4,"pump_state":false}}
```

Nhiệt độ °C (giới hạn parser -40..85); độ ẩm khí và đất 0..100 phần trăm (không phải raw ADC). Đơn vị/hiệu chuẩn phải thống nhất với CSV. `pump_state` boolean, không string hoặc 0/1. Relay state không chứng minh dòng nước; nếu không có feedback điện/cảm biến dòng, ghi rõ đây là logical relay state. Không dùng state lưu cũ.

Telemetry theo yêu cầu (phải đo thật ngay khi nhận lệnh, giữ `command_id` làm `request_id`):

```json
{"version":1,"type":"telemetry","node_id":"node_01","boot_id":"boot_a18","seq":23,"request_id":"d95f9c38c8fe4bdba49b","source":"on_demand","data":{"temperature":30.6,"air_humidity":68.1,"soil_moisture":28.6,"pump_state":false}}
```

Heartbeat (không thay mẫu cảm biến):

```json
{"version":1,"type":"heartbeat","node_id":"node_01","boot_id":"boot_a18","seq":24,"pump_state":false}
```

ACK application-level (không phải callback ESP-NOW send thành công):

```json
{"version":1,"type":"ack","node_id":"node_01","boot_id":"boot_a18","seq":25,"command_id":"d95f9c38c8fe4bdba49c","success":true,"pump_state":true}
```

Event trạng thái bơm thay đổi (kể cả timer tự tắt):

```json
{"version":1,"type":"event","node_id":"node_01","boot_id":"boot_a18","seq":26,"pump_state":false,"event":"timer_expired"}
```

Error:

```json
{"version":1,"type":"error","node_id":"node_01","boot_id":"boot_a18","seq":27,"message":"DHT20 conversion failure"}
```

Gateway ghi sự kiện và disarm khi frame error. Không dùng register/config tự động từ thiết bị không tin cậy; node allow-list trong YAML/firmware được quản trị thủ công.

## 3. Commands đến Node

UART bridge chuyển các trường sau, thêm `ttl_ms` là TTL còn lại tính từ `expires_at_ms` host. Ví dụ minh họa timestamp, không copy nguyên lệnh để gửi:

```json
{"version":1,"type":"command","command_id":"d95f9c38c8fe4bdba49c","target":"node_01","action":"PUMP_ON","session":"8ca6a10e","expires_at_ms":1800000004000,"ttl_ms":3500,"duration_sec":5}
```

- `PUMP_ON`: relay chỉ bật đúng node, `duration_sec` số nguyên 1..120 và còn phải nhỏ hơn giới hạn an toàn hardcoded của firmware. Không kéo dài khi nhận lệnh trùng hoặc khi bơm đang chạy; báo `success:false` nếu không chấp nhận. ACK sau khi thực thi và trả state thực. Timer tắt tự động độc lập gateway.
- `PUMP_OFF`: ưu tiên cao, idempotent; tắt ngay kể cả đang lỗi, ACK có state false; bỏ mọi PUMP_ON đang xếp hàng trước đó. Firmware không được mở bơm lại do retransmit cũ. Lệnh OFF mất kết nối không thể bảo đảm đến nơi — timer/watchdog và dừng vật lý vẫn cần.
- `READ_SENSORS`: đọc mới DHT20 và soil; phản hồi telemetry kèm request_id = command_id; không thay đổi timer đọc định kỳ. Không cần ACK riêng cho READ.
- `SET_INTERVAL`: thêm `interval_sec` (2..3600). Đổi chu kỳ đọc, ACK success và pump state. Gateway retry khi telemetry tiếp theo nếu chưa xác nhận.

Master chuyển TTL còn lại giảm theo thời gian xử lý (monotonic), không reset TTL khi retry, drop lệnh quá hạn. `expires_at_ms` dùng host, ESP32 không cần NTP: dùng `ttl_ms` và thời điểm nhận theo monotonic tick; phát radio ngay, không xếp hàng dài. `session` phân biệt mỗi lần bridge kết nối, Gateway không gởi lệnh từ session cũ. Đừng tự replay lệnh sau reboot. Dedupe command_id tối thiểu 2 phút hoặc trong scope session; giữ kết quả để trả ACK lặp mà không chạy lại action. Node phải chấp nhận command từ Master đã pair, chống replay theo peer/session. Protocol wire ESP-NOW nội bộ có thể là struct nhị phân do nhóm firmware thiết kế (không bắt buộc JSON ở radio); kiểm tra kích thước, version, endian và message type trước parse. Master chỉ route tới MAC allow-list; bật ESP-NOW encrypted unicast (PMK/LMK riêng), không broadcast command. Gateway TLS không bảo vệ đoạn ESP-NOW/UART vật lý.

## 4. Safety firmware bắt buộc

- Relay/mạch khởi động ở OFF ngay lúc boot, reset, brownout; cấu hình pin an toàn theo active-high/low và điện trở pull phù hợp. Timer độc lập phần nhận message; khi MCU reboot không khôi phục trạng thái ON.
- Hạn tuyệt đối pulse theo giới hạn bơm thực tế; watchdog và mất Master/keepalive → OFF. Có bảo vệ cạn nước, quá dòng, dry-run, kẹt relay nếu hệ thống thực có nguy cơ. Gateway hiện không có hardware feedback độc lập cho các lỗi đó.
- Không dùng delay blocking theo thời gian tưới; dùng millis/FreeRTOS timer (xử lý wrap-safe). Tắt bơm khi đến deadline dù mất UART/MQTT/ESP-NOW/PC. Không kéo dài bởi READ hoặc heartbeat; PUMP_OFF/E-stop ưu tiên.
- Master và Sub-Node firmware chưa được nhóm cung cấp; đây là giao thức để hai nhóm phát triển song song. Simulator thực thi cùng interface và timer logic, không chứng minh timing/radio thật.

## 5. MQTT giữa host và container

| Topic | Publisher | Subscriber | QoS |
|---|---|---|---|
| iot/bridge/status | bridge | gateway | 1 retained, TTL check |
| iot/bridge/frame | bridge | gateway | 1 non-retained |
| iot/bridge/command | gateway | bridge | 1 non-retained |

Envelope frame: `{"session":"...","ts":1800000000000,"frame":{...}}`. `ts` là lúc host bridge tiếp nhận, không phải đo bằng đồng hồ Node. Firmware không buffer stale samples; nếu cần store-and-forward trong firmware phải bổ sung sample timestamp + freshness protocol trước khi dùng cho actuation. Status `{session,ts,online,simulation}` cập nhật mỗi 2 giây. Khi mất status 8 giây Gateway hủy phiên và đưa zone về OFF; MQTT QoS1 không phải application ACK. Bridge mode simulation được kiểm tra so với YAML. Mọi topic command không retained và TTL ngắn. Không resend command PUMP_ON tự động; lỗi ACK dẫn đến stop best-effort + fault. Timestamp UTC milliseconds.

## 6. RPC platform

Topic `v1/devices/me/rpc/request/<id>` payload `{ "method":"readSensors", "params": {"issued_at_ms":...,"nonce":"..."} }`; response `v1/devices/me/rpc/response/<id>` có `ok`, `error` hoặc `data`. Mỗi zone dùng token riêng. Các request có tác động (đọc mới có thể kích hoạt AUTO, set mode, profile, sync, notification, retrain, reset) đòi nonce và thời gian phát trong 15s (dung sai giờ tương lai 3s); widget tự sinh. STOP/OFF/E-stop luôn được phép bỏ freshness để fail-safe. `getStatus`, `getOptions`, `getHistory` chỉ đọc trạng thái hiện tại, không kích hoạt AI. Không dùng persistent RPC cho actuation.

| Method | params bổ sung | Phản hồi |
|---|---|---|
| readSensors | không | ok + request_id + data mới; timeout 10s |
| readAllSensors | không | results theo node; có thể partially fail |
| getStatus | không | status/AI/profile |
| getOptions | không | options từ dataset, revision |
| getHistory | không | 40 samples, 15 events |
| setMode | mode AUTO/MANUAL/OFF | mode |
| pumpOn | duration_sec integer | accepted, command_id |
| pumpOff | không | OFF request, disarm |
| emergencyStop | không | persistent latch + OFF request |
| resetSafety | — | local only, phải xác nhận OFF |
| setPlantProfile | crop ID, soil_type, Seedling Stage, revision | new revision hoặc conflict |
| retrainAI | — | local only, training accepted |
| sendNotification | không | event user_notification |
| syncNow | không | immediate telemetry outbox |

`ok:true` cho pumpOn chỉ nghĩa accepted gửi lệnh, không đồng nghĩa ON. Dashboard lấy `pump_state_known`, `pump_state`, `command_pending` từ trạng thái thực; khi mất mạng không hiển thị OFF thay UNKNOWN. `getHistory` chỉ trả bounded history Gateway, nếu Cloud offline dùng timeseries widget của Cloud để xem các sample đã đồng bộ.

## v1.1: RPC cấu hình công thức

Không đổi UART/ESP-NOW protocol version 1. Mỗi pulse vẫn là PUMP_ON với duration_sec nguyên, độc lập command_id, cần ACK và timer OFF độc lập. `setIrrigationFormula` params: `revision` (int), `irrigation_formula` (object với area_dm2, depth_dm, flow_rate_lps, coefficient), `issued_at_ms`, `nonce`. Phản hồi thành công có `ok`, `revision`, `irrigation_formula`; lỗi revision_conflict trả cấu hình hiện tại. `getStatus` trả config_revision, irrigation_formula, irrigation_calculated_sec, irrigation_calculated_liters, irrigation_planned_sec, irrigation_remaining_sec. `getOptions` trả profile và irrigation_formula. Cả profile và formula dùng chung revision; attributes chứa irrigation_formula. Không gửi lệnh ON từ raw attribute updates.
