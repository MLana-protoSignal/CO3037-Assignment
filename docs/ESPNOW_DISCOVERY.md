# Ghép ESP-NOW và tự tạo thiết bị trên ThingsBoard Local

Widget **Thiết bị ESP-NOW** gửi yêu cầu quét đến YoloUNO Master. Master quét kênh 1 để tìm các Sub-Node quảng bá SSID `YoloSub-<MAC STA>`. RSSI là cường độ tín hiệu mà Master đo được khi quét. Khi chọn **Ghép nối**, Master gửi yêu cầu đọc qua ESP-NOW và chờ phản hồi khớp MAC và mã yêu cầu.

Master lưu tối đa tám MAC đã ghép trong bộ nhớ NVS và tiếp tục lấy mẫu sau khi khởi động lại. Python gateway lưu xác nhận ghép và hàng đợi telemetry trong SQLite. Khi nhận mẫu độ ẩm đất hợp lệ đầu tiên, gateway đăng ký thiết bị `ESP32 <MAC>` rồi gửi telemetry qua MQTT Gateway API của ThingsBoard. Thiết bị có tên ổn định theo MAC.

## Thiết lập dashboard một lần

Khởi tạo ThingsBoard Local và tài khoản Tenant Admin theo phần Quick start trong [README](../README.md). Sau đó chạy từ thư mục dự án.

```powershell
.\.venv\Scripts\python.exe scripts/provision_platform.py --target local --espnow-discovery
docker compose up -d --build gateway
```

Script tạo hoặc tái sử dụng **ESP-NOW Local Gateway**, bật cờ Gateway, lưu token vào `secrets/platform-tokens.env` và in địa chỉ dashboard. Để thêm widget vào dashboard tưới đang dùng, chạy lệnh provision với `--dashboard-id <UUID-trên-URL-dashboard>`. Các widget cũ được giữ lại.

Trên dashboard, bấm **Tìm node**, chọn một MAC rồi bấm **Ghép nối**. Khi widget hiển thị số đo, vào **Entities → Devices → ESP32 <MAC> → Latest telemetry** để xem dữ liệu. MQTT gửi lại hàng đợi khi ThingsBoard kết nối trở lại. Nếu không có mẫu hợp lệ từ ADC, trạng thái sẽ tiếp tục chờ mẫu trước khi tạo thiết bị.

## Thay hai ô Smart Irrigation bằng danh sách theo MAC

Để đổi dashboard ThingsBoard Local hiện có, dùng UUID trong URL dashboard. Lệnh sau cập nhật widget ESP-NOW và gỡ hai ô Smart Irrigation của `node_01` và `node_02` khỏi dashboard.

```powershell
.\.venv\Scripts\python.exe scripts/provision_platform.py --target local --espnow-discovery --replace-irrigation-panels --dashboard-id "UUID-CUA-DASHBOARD"
docker compose up -d --build gateway
```

Mỗi Sub-Node đã ghép tự có một ô theo MAC. Ô hiển thị số đo ngay khi gateway nhận được mẫu. Vùng ESP-NOW đủ điều kiện tự tưới theo ML. Để tưới theo yêu cầu, nhập số giây rồi bấm **Bật bơm** khi bơm đang rảnh. **Dừng bơm**, **Dừng khẩn**, **Đọc cảm biến** và **Xóa lỗi (OFF)** có trong từng ô. Thiết bị ThingsBoard và lịch sử của hai vùng cũ được giữ để có thể tra cứu. Đăng ký email ở cuối widget dùng chung cho cả hệ thống.

Khi `espnow_auto_zone_template: node_02` được bật trong `config/gateway.yaml`, MAC chưa có vùng được cấp vùng dựa trên hồ sơ cây và giới hạn của mẫu `node_02`. Vùng mới chờ mẫu hợp lệ đã xác thực, xác nhận bơm OFF và hết thời gian nghỉ trước khi ML tự tưới. MAC đã cấu hình trong YAML dùng vùng đã gán.

Để dọn dashboard, đợi bơm tắt và hết lệnh đang chờ rồi bấm **Xóa ô khỏi dashboard**. Gateway lưu trạng thái ẩn và tạm dừng tưới của vùng đó. Ghép lại cùng MAC để hiện ô và tiếp tục tưới. Thiết bị, dữ liệu và hồ sơ vùng vẫn có thể dùng lại.

## Chạy mô phỏng

Chọn `GATEWAY_CONFIG_FILE=./config/demo.yaml` trong `.env`, khởi động lại gateway và chạy simulator.

```powershell
.\.venv\Scripts\python.exe scripts/run_host.py sim --config config/demo.yaml
```

Widget có hai MAC mô phỏng để chọn. ThingsBoard đặt tên thiết bị mô phỏng theo dạng `ESP32 Demo <MAC>`. Hàng đợi và danh sách ghép của demo dùng phạm vi riêng trong SQLite. Sau khi khởi động lại simulator, bấm ghép lại để simulator tiếp tục phát mẫu với cùng MAC.

## Dùng hai bo YoloUNO

Hai dự án PlatformIO nằm trong `firmware/master` và `firmware/sub_node`. Master dùng USB CDC ở 115200 baud và đọc DHT20 qua I²C, với SDA GPIO 11 và SCL GPIO 12. Sub-Node đọc độ ẩm đất từ ADS1115 và công bố MAC STA trên kênh 1. Giá trị hiệu chuẩn ADC nằm trong `firmware/sub_node/include/moisture_monitor.h`.

Tạo khóa xác thực radio trước khi biên dịch. Chạy lệnh này một lần từ thư mục dự án để tạo `secrets/espnow_key.h`. Dùng cùng file khóa khi build Master và tất cả Sub-Node trong hệ thống.

```powershell
.\.venv\Scripts\python.exe -c "from scripts.setup import generate_radio_key; generate_radio_key()"
```

```powershell
pio run -d firmware/master
pio run -d firmware/sub_node
```

Nạp cả hai bản mới vì định dạng gói ESP-NOW đã thay đổi. Chạy `pio run -d firmware/master -t upload --upload-port COMx` với cổng của Master và `pio run -d firmware/sub_node -t upload --upload-port COMy` với cổng của Sub-Node.

Chọn `GATEWAY_CONFIG_FILE=./config/gateway.yaml` trong `.env`, khởi động lại gateway và chạy UART bridge với cổng COM của Master.

```powershell
.\.venv\Scripts\python.exe scripts/run_host.py serial --port COM5 --baud 115200
```

## Tính và điều khiển tưới theo từng MAC

Khi bơm nghỉ, Master đọc cảm biến theo chu kỳ đã đặt của từng Sub-Node. Gateway tính nhu cầu tưới khi nhận mẫu hợp lệ. Xác suất trên 50% cho phép lập kế hoạch tưới theo công thức của vùng nếu đáp ứng các điều kiện an toàn. Thời gian của kế hoạch vẫn có thể chia thành nhiều lượt bật theo giới hạn mỗi lượt của vùng. Khi bơm chạy, Master đọc nhanh để giám sát.

Trên từng thẻ Sub-Node, nhập **Chu kỳ đọc và cập nhật số đo (phút)** từ 1 đến 1.440 rồi bấm **Lưu chu kỳ**. Gateway gửi mẫu đầu tiên lên ThingsBoard Local và CoreIoT, sau đó gửi theo chu kỳ đã đặt, mặc định 30 phút. Nút **Đọc cảm biến** yêu cầu một mẫu ngay để gateway xử lý. Lệnh bật thủ công qua dashboard hoặc CoreIoT có giới hạn 100.000 giây.

Để dùng tính năng chu kỳ với phần cứng, cập nhật widget discovery trên ThingsBoard Local, build lại gateway, chạy lại UART bridge và nạp firmware mới cho Master. Gói radio của Sub-Node giữ nguyên định dạng.

1. Ghép từng Sub-Node từ dashboard. Trong `config/gateway.yaml`, thêm `espnow_mac: "MAC-THẬT-CỦA-SUB-NODE"` vào zone tương ứng và giữ `sensor_interval_sec: 10`. Mỗi MAC chọn một zone. Cấu hình loại cây, loại đất, giai đoạn sinh trưởng, lưu lượng, giới hạn và thời gian nghỉ cho zone đó.
2. Dùng `commissioned: false` để thử trước. Cập nhật widget hiện có bằng lệnh provision với `--espnow-discovery --dashboard-id <UUID>`, rồi chạy `docker compose up -d --build gateway`. Chạy lại UART bridge để dùng bộ mã hóa lệnh mới.
3. Widget hiển thị độ ẩm đất từng Sub-Node, nhiệt độ và độ ẩm không khí từ Master, cùng đề xuất tưới riêng cho từng vùng. Kiểm tra số đo, MAC và trạng thái relay bằng tải giả trước khi đặt `commissioned: true` cho vùng đã kiểm định.
4. Khi nhận mẫu hợp lệ và các điều kiện cho phép, gateway dùng LightGBM và công thức tưới của vùng để phát lệnh cho đúng MAC. **Dừng bơm** cắt lần tưới hiện tại. **Dừng khẩn** khóa các lần tưới tiếp theo đến khi xóa lỗi. Sub-Node tự tắt relay khi hết thời gian lệnh hoặc mất mẫu độ ẩm đất mới. Master xem mẫu DHT20 cũ quá 6 giây là không hợp lệ.

Các thiết bị mới vẫn được tạo tự động trên ThingsBoard Local khi có độ ẩm đất hợp lệ. Thiết bị chưa gán zone có thể hiển thị dữ liệu cảm biến trong lúc chuẩn bị cấu hình tưới. Dữ liệu nhiệt độ và độ ẩm không khí đo tại vị trí đặt Master được dùng chung cho các vùng.

## Gán Device Profile tự động

Trong **MQTT CoreIoT Gateway** trên dashboard ThingsBoard Local, nhập một bộ **Client ID**, **Username** và **Password** dùng chung cho kết nối gateway của các Sub-Node. Bấm **Lưu và kết nối lại** để thay kết nối MQTT đó. Có thể để trống Client ID để gateway tự tạo. Thông tin lưu qua dashboard ưu tiên hơn biến `COREIOT_GATEWAY_*` và được giữ trong cơ sở dữ liệu SQLite của gateway. Password được che khi nhập, không gửi lại trong RPC response và cần được bảo vệ cùng bản sao cơ sở dữ liệu. Dùng bộ thông tin MQTT Basic của Gateway Device đã có trên CoreIoT.

`platforms.local.espnow_device_profile` và `platforms.coreiot.espnow_device_profile` là tên Device Profile của thiết bị ESP-NOW con trên từng nền tảng. Cấu hình mẫu chọn `Irrigation`. Khi có mẫu hợp lệ đầu tiên, gateway đăng ký thiết bị theo MAC với thông điệp `{"device":"ESP32 <MAC>","type":"Irrigation"}` trên `v1/gateway/connect`. Gateway đợi MQTT PUBACK trước khi gửi telemetry. Nếu giá trị profile để trống, nền tảng dùng profile mặc định khi tạo thiết bị.

Device Profile được chọn khi nền tảng tạo thiết bị mới. Với thiết bị đã tồn tại, đổi profile trong **Entities → Devices → Edit** để giữ thiết bị và lịch sử cũ. Profile của thiết bị trên ThingsBoard/CoreIoT và hồ sơ cây trồng trong `zones[].profile` phục vụ hai chức năng riêng.

### Bật gửi thiết bị ESP-NOW con lên CoreIoT

1. Trên CoreIoT, tạo hoặc dùng lại một Device bật **Is gateway** và cấu hình **MQTT Basic** cho chính Gateway Device. Dùng thông tin xác thực của gateway này trong `secrets/coreiot-basic.env`.

   ```dotenv
   COREIOT_GATEWAY_USERNAME=your_gateway_username
   COREIOT_GATEWAY_PASSWORD=your_gateway_password
   # COREIOT_GATEWAY_CLIENT_ID=your_gateway_client_id
   ```

2. Trong YAML đang được `.env` chọn, đặt `platforms.coreiot.enabled: true`, `espnow_gateway_enabled: true` và `espnow_device_profile: Irrigation` trong mục `coreiot`. Tạo profile đó trước nếu cần quy tắc, cảnh báo hoặc tham số cụ thể.
3. Chạy `docker compose up -d --build gateway`. Đợi mẫu mới từ Sub-Node đã ghép, rồi kiểm tra **Entities → Devices → ESP32 <MAC> → Details / Latest telemetry** trên CoreIoT. Demo dùng tên `ESP32 Demo <MAC>`.

ThingsBoard Local và CoreIoT có hàng đợi riêng. Ghép nối ESP-NOW chạy qua ThingsBoard Local. Gateway CoreIoT dùng thông tin xác thực riêng cho thiết bị con. Các thiết bị cấu hình sẵn theo vùng như `Irrigation node_01` dùng thông tin MQTT riêng của chúng.

### Điều khiển bơm từ CoreIoT

Gửi RPC server-side hai chiều với method `setPumpTime` đến thiết bị đích. Đối với `ESP32 <MAC>`, gateway định tuyến lệnh dựa trên MAC đã ghép và cấu hình `espnow_mac` của vùng. Đối với `Irrigation node_01`, lệnh đi qua kết nối MQTT của chính thiết bị đó.

```json
{"method":"setPumpTime","params":{"pump_time":5}}
```

`pump_time` là số giây nguyên. Gateway cũng nhận `"params":5` và `{"seconds":5}` như trong mã tham khảo. Dùng RPC tức thời, với `persistent: false` nếu gọi qua REST API. Tham số số đơn không cung cấp thời điểm phát lệnh. Gateway loại tin MQTT retained và chống xử lý lặp bằng mã yêu cầu. Để truyền cả thời điểm phát và mã chống lặp, dùng object chứa `pump_time`, `issued_at_ms` và `nonce`.

Đối với vùng ESP-NOW, gửi số giây dương khi bơm đang rảnh. Gateway xử lý ngay nếu vùng đã được cấp phép, liên kết đang hoạt động, mẫu hợp lệ và bơm xác nhận OFF. Khi lệnh ML đang chờ ACK hoặc đang chạy, gateway trả `ok: false`, `success: false`, `status: "pump_busy_auto"`. Lệnh bị từ chối sẽ không được thực hiện lại tự động. `pump_time: 0` yêu cầu dừng ngay. Phản hồi `accepted` nghĩa là gateway đã gửi lệnh bật và đang chờ xác nhận.

Lệnh tưới thủ công qua CoreIoT hoặc ThingsBoard Local dùng thời lượng 32 bit của firmware (tối đa 4.294.967.295 giây) và bộ hẹn giờ trên Sub-Node. Giới hạn thời lượng mỗi đợt trong YAML áp dụng cho tưới theo ML. Hai bo cần cùng phiên bản ESP-NOW mới. Lệnh tưới thủ công đang chạy không bị dự đoán mới của ML ngắt giữa chừng. Gateway tiếp tục đánh giá theo ML sau khi bơm ngừng và hết thời gian nghỉ.

Nếu vùng ESP-NOW bị dừng vì mất mẫu cảm biến, AUTO phục hồi sau hai mẫu định kỳ hợp lệ, đã xác thực và sau khi bơm xác nhận OFF. Vùng ESP-NOW không có hạn mức theo giờ. Tưới theo ML vẫn chia thành các đợt và tuân theo thời gian nghỉ.

### Địa chỉ nhận cho Rule Chain

Cập nhật widget ThingsBoard bằng `scripts/provision_platform.py --target local --irrigation-widget-only --discovery-widget-only` hoặc widget CoreIoT bằng `scripts/provision_platform.py --target coreiot --url https://app.coreiot.io --irrigation-widget-only`. Smart Irrigation nhắm tới thiết bị theo vùng (ví dụ `Irrigation node_01`) đang kết nối MQTT với gateway. Cần có quyền gửi RPC đến thiết bị trên nền tảng.

Trong widget, nhập email người nhận rồi bấm **Đăng ký**. Gateway lưu địa chỉ và lịch gửi trong SQLite. Báo cáo đầu tiên đến hạn sau 1 giờ. Mỗi kỳ, gateway dùng mẫu hợp lệ mới nhất đã lưu của từng Sub-Node đã ghép nối. Báo cáo ghi thời điểm lấy mẫu theo UTC và đánh dấu node chưa có mẫu. Khi chưa có node ghép nối, gateway bỏ qua kỳ đó. **Hủy nhận** dừng lịch gửi và xóa báo cáo còn trong hàng đợi. Nếu mất kết nối CoreIoT qua nhiều kỳ, gateway giữ bản tổng hợp mới nhất để gửi khi kết nối lại.

Gateway gửi báo cáo dưới dạng telemetry của **Gateway Device trên CoreIoT**. Trong Rule Chain có sẵn, cho telemetry của Gateway Device đi vào nhánh gửi mail khi `msg.report_type === 'espnow_summary' && !!msg.email`. Dùng `email` làm địa chỉ nhận, `report_body` làm nội dung văn bản, và `node_count` nếu cần số node trong tiêu đề. Có thể dùng `report_id` để loại trùng khi MQTT gửi lại cùng một báo cáo. Nếu Rule Chain có nhánh lập lịch gửi cũ, cập nhật nhánh đó để mỗi bản tin tổng hợp kích hoạt một email.

Telemetry của từng thiết bị ESP-NOW con vẫn có `temperature` (°C), `humidity` (%), `MOI` (%), `pump_time` (số giây của lần bật gần nhất đã được node xác nhận, mặc định 0) và `email`. Trường `email` trong các bản tin cảm biến có giá trị rỗng. Hai số đo từ DHT20 dùng `null` nếu mẫu thiếu dữ liệu.

## Giao thức cho discovery

- ThingsBoard gọi RPC hai chiều trên Gateway Device. Widget dùng `getEspNowStatus`, `scanEspNow` và `pairEspNow`.
- Bridge chuyển lệnh discovery xuống UART thành dòng `SCAN_ESPNOW <id> <ttl_ms>` hoặc `PAIR_ESPNOW <id> <ttl_ms> <mac>`. Lệnh vùng dùng `CTRL_ESPNOW <id> <ttl_ms> <mac> <action> <duration_sec>`. Master trả về JSON theo dòng với `type` là `espnow_scan`, `espnow_pair`, `espnow_sample` hoặc `espnow_ack`. Kết quả RPC phải khớp phiên bridge và ID lệnh.
- Các gói ESP-NOW có định dạng trong `firmware/common/espnow_sensor.h`. Master kiểm tra phản hồi theo MAC và nonce. Khóa chung xác thực lệnh và phản hồi tưới. Mỗi lệnh bật relay còn cần mã dùng một lần lấy từ phản hồi đọc mới của chính Sub-Node.
