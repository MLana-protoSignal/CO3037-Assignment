# Intelligent Local IoT Gateway

Hệ thống tưới nhiều vùng dùng YoloUNO ESP32-S3. Sub-Node đọc độ ẩm đất và điều khiển relay bơm. Master đọc nhiệt độ và độ ẩm không khí từ DHT20, rồi chuyển gói ESP-NOW qua USB UART đến gateway. Gateway tính thời gian tưới bằng LightGBM và công thức của từng vùng, đồng thời gửi dữ liệu lên ThingsBoard Local và CoreIoT.

```text
Sub-Node (cảm biến đất, relay) ⇄ ESP-NOW ⇄ Master (DHT20)
                                              ⇅ USB UART
                                     UART bridge trên Windows
                                              ⇅ MQTT TLS
                      Mosquitto ⇄ Gateway Python
                                    ├── SQLite
                                    ├── ThingsBoard Local
                                    └── CoreIoT
```

## 1. Chuẩn bị

- Windows 10/11, Docker Desktop ở chế độ Linux containers, Python 3.12 và PlatformIO CLI (`pio`).
- Một bo Master và các bo Sub-Node, cáp USB truyền dữ liệu, cảm biến và relay phù hợp. Mở PowerShell ở thư mục chứa `docker-compose.yml`.
- Internet để tải thư viện và Docker image lần đầu, hoặc để kết nối CoreIoT.

Trong lần chạy đầu, giữ nguồn bơm thật ngắt và thử relay bằng LED hoặc tải giả. Kiểm tra các mục `commissioned` trong [config/gateway.yaml](config/gateway.yaml). Khi bật `espnow_auto_zone_template`, vùng mới tạo khi ghép MAC có thể tự tưới sau khi đủ điều kiện.

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
```

Script tạo môi trường Python, `.env`, chứng chỉ Mosquitto và các tệp thông tin xác thực còn thiếu. Trong `.env`, chọn cấu hình phần cứng.

```dotenv
GATEWAY_CONFIG_FILE=./config/gateway.yaml
```

## 2. Khóa và nạp firmware ESP-NOW

Cây firmware dùng trên máy này nằm ở `D:\CO3037-Assignment-feature-Firmware\firrm`. Chỉnh biến `$firmwareRoot` nếu bạn đặt cây firmware ở đường dẫn khác. Cả hai bản build dùng cùng tệp `secrets\espnow_key.h` ở gốc cây firmware.

### Cài khóa cho lần nạp đầu tiên

Nếu cây firmware đã có khóa đang dùng, giữ tệp đó và dùng chung khi nạp Master lẫn tất cả Sub-Node. Nếu chưa có khóa, dùng khóa được script setup tạo trong workspace:

```powershell
$firmwareRoot = 'D:\CO3037-Assignment-feature-Firmware\firrm'
$firmwareSecrets = Join-Path $firmwareRoot 'secrets'
$firmwareKey = Join-Path $firmwareSecrets 'espnow_key.h'
New-Item -ItemType Directory -Path $firmwareSecrets -Force | Out-Null
if (-not (Test-Path -LiteralPath $firmwareKey)) {
    Copy-Item -LiteralPath '.\secrets\espnow_key.h' -Destination $firmwareKey
}
```

### Đổi khóa ESP-NOW

Khóa xác thực HMAC là 32 byte ngẫu nhiên. Chỉ đổi khi có thể nạp lại Master và **tất cả** Sub-Node trong cùng đợt. Dừng bơm và ngắt nguồn tải bơm trước khi đổi. Giữ tệp khóa và bản sao lưu trong thư mục `secrets`, ngoài Git và các kênh chia sẻ.

Chạy đoạn sau trong cùng PowerShell đã đặt `$firmwareKey`. Nó sao lưu khóa cũ, sinh khóa mới bằng script của dự án và chép khóa mới vào cây firmware.

```powershell
$keyBackupSuffix = Get-Date -Format 'yyyyMMdd-HHmmssfff'
if (Test-Path -LiteralPath $firmwareKey) {
    Copy-Item -LiteralPath $firmwareKey -Destination "$firmwareKey.$keyBackupSuffix.bak" -ErrorAction Stop
}
if (Test-Path -LiteralPath '.\secrets\espnow_key.h') {
    Move-Item -LiteralPath '.\secrets\espnow_key.h' -Destination ".\secrets\espnow_key.h.$keyBackupSuffix.bak" -ErrorAction Stop
}
.\.venv\Scripts\python.exe -c "from scripts.setup import generate_radio_key; generate_radio_key()"
if ($LASTEXITCODE -ne 0) { throw 'Tạo khóa ESP-NOW thất bại' }
Copy-Item -LiteralPath '.\secrets\espnow_key.h' -Destination $firmwareKey -Force -ErrorAction Stop
```

### Nạp các bo

Tra cổng COM của từng bo trong **Device Manager → Ports (COM & LPT)**. Đóng UART bridge và Serial Monitor trước khi nạp. Thay `COM5` và `COM6` bằng cổng thực tế. Lặp lại lệnh Sub-Node cho từng bo.

```powershell
pio run -d (Join-Path $firmwareRoot 'firm\master') -t upload --upload-port COM5
pio run -d (Join-Path $firmwareRoot 'firm\sub_node') -t upload --upload-port COM6
```

Sau khi đổi khóa, dùng **Đọc cảm biến** để kiểm tra đủ ba số đo và xác thực thành công trước khi cấp lại nguồn bơm. Nếu báo chưa xác thực, kiểm tra cả hai bản firmware đã được build và nạp lại với cùng tệp khóa.

## 3. Khởi động ThingsBoard Local và gateway

Khởi tạo cơ sở dữ liệu ThingsBoard ở lần cài mới:

```powershell
docker compose up -d postgres mosquitto
docker compose run --rm -e INSTALL_TB=true -e LOAD_DEMO=false thingsboard-ce
docker compose up -d thingsboard-ce
```

### Đăng nhập quản trị hệ thống và tạo Tenant Admin

1. Mở [ThingsBoard Local](http://localhost:8080). Khi khởi tạo cơ sở dữ liệu mới bằng lệnh ở trên, ThingsBoard tự tạo tài khoản **System Administrator** với email `sysadmin@thingsboard.org` và mật khẩu ban đầu `sysadmin`. Nếu hệ thống đã được cài đặt, dùng mật khẩu hiện tại hoặc hỏi người đã cài hệ thống. Đổi mật khẩu mặc định sau lần đăng nhập đầu tiên. [Tài liệu cài đặt ThingsBoard CE](https://thingsboard.io/docs/installation/docker-windows/)
2. Trong giao diện System Administrator, vào **Tenants → + Add tenant**. Nhập tên tenant, ví dụ `IoT Irrigation`, rồi bấm **Add**. Nếu đã có tenant của dự án thì chọn tenant đó.
3. Ở hàng của tenant, bấm **Manage tenant admins → + Add user**. Nhập email của tài khoản quản trị bạn muốn dùng, chọn **Display activation link**, rồi bấm **Add**. ThingsBoard sẽ hiện liên kết kích hoạt ngay trên màn hình mà không cần máy chủ gửi mail. [Tài liệu tạo Tenant Admin](https://thingsboard.io/docs/user-guide/multi-tenancy/#create-tenant-administrator)
4. Sao chép liên kết kích hoạt và mở trong cửa sổ riêng tư để đặt mật khẩu. Đăng nhập ThingsBoard bằng email vừa nhập và mật khẩu vừa đặt. Khi script bên dưới hỏi `Tenant admin email` và mật khẩu, dùng chính tài khoản vừa kích hoạt.

```powershell
.\.venv\Scripts\python.exe scripts/provision_platform.py --target local --espnow-discovery
docker compose up -d --build gateway
```

Script tạo hoặc tái sử dụng ESP-NOW Local Gateway, đăng ký widget và in địa chỉ dashboard. Để cài widget lên dashboard hiện có, thêm `--dashboard-id <UUID>`. Để cập nhật widget đã cài, dùng `--target local --discovery-widget-only`.

Mở PowerShell thứ hai và chạy UART bridge. Thay `COM5` bằng cổng của Master.

```powershell
.\.venv\Scripts\python.exe scripts/run_host.py serial --port COM5 --baud 115200
```

## 4. Ghép và kiểm tra Sub-Node

1. Trên dashboard, bấm **Tìm node**, chọn MAC rồi bấm **Ghép nối**.
2. Bấm **Đọc cảm biến**. Kiểm tra thời điểm đo, độ ẩm đất từ Sub-Node, nhiệt độ và độ ẩm không khí từ Master. Khi có mẫu hợp lệ, thiết bị `ESP32 <MAC>` xuất hiện trong **Entities → Devices**.
3. Bấm **Nạp cấu hình** để chọn hồ sơ cây trồng, rồi đặt chu kỳ đọc và cập nhật số đo theo phút. Nếu AI không tính được thời gian tưới, xem dòng **Chi tiết AI** trên thẻ của MAC đó.
4. Với tải giả, thử **Bật bơm**, **Dừng bơm** và **Dừng khẩn**. Kiểm tra relay tự tắt đúng hạn và thử mất kết nối. Chỉ cấp nguồn cho bơm thật sau khi đã kiểm tra cảm biến, relay và cơ chế dừng vật lý.

Xem [hướng dẫn ESP-NOW](docs/ESPNOW_DISCOVERY.md) và [kế hoạch kiểm thử](docs/TEST_PLAN.md) để kiểm tra từng bước trên mạch.

## 5. Kết nối CoreIoT

Tạo hoặc chọn thiết bị đã bật chế độ Gateway trong CoreIoT và đặt thông tin **MQTT Basic** cho thiết bị đó. Trong `config/gateway.yaml`, kiểm tra `platforms.coreiot.enabled`, `espnow_gateway_enabled`, endpoint MQTT và tên `espnow_device_profile`.

Điền thông tin MQTT của Gateway Device vào mục **MQTT CoreIoT Gateway** trên dashboard local. Nếu cấu hình bằng tệp khi triển khai, dùng ba biến sau trong `secrets/coreiot-basic.env` rồi tạo lại container gateway. Thông tin đã lưu qua dashboard được ưu tiên khi gateway khởi động.

```dotenv
COREIOT_GATEWAY_USERNAME=<username-cua-gateway>
COREIOT_GATEWAY_PASSWORD=<password-cua-gateway>
COREIOT_GATEWAY_CLIENT_ID=<client-id-neu-da-thiet-lap>
```

Sau khi gateway kết nối, bấm **Đọc cảm biến** và mở **Latest telemetry** của `ESP32 <MAC>` trên CoreIoT. Nếu thiết bị đã tồn tại với profile `default`, sửa Device Profile trên chính thiết bị đó để giữ lịch sử. [Cấu hình MQTT Basic](docs/COREIOT_MQTT_BASIC.md)

## 6. Vận hành

```powershell
docker compose ps
docker compose logs --tail 100 gateway
docker compose logs --tail 100 mosquitto
```

Để dừng, chạy `.\scripts\stop.ps1` khi UART bridge còn chạy để gateway có thể gửi lệnh tắt bơm. Sau đó dừng UART bridge bằng `Ctrl+C`. Các volume `tb-db` và `gateway-data` lưu dữ liệu ThingsBoard và gateway giữa các lần khởi động.

Khi chỉ mất Internet, ThingsBoard Local và tưới tự động vẫn có thể hoạt động khi ESP-NOW, UART bridge và Mosquitto nội bộ còn kết nối. Gateway giữ telemetry CoreIoT trong hàng đợi SQLite và gửi lại khi mạng phục hồi.
