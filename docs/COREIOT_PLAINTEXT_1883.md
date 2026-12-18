# CoreIoT MQTT Basic qua TCP/1883, không TLS — Gateway v1.1

Đây là cấu hình thử nghiệm theo yêu cầu. **Username và Password sẽ truyền không được mã hóa qua Internet**. Tùy chọn `tls: false` chỉ được cho phép trên `platforms.coreiot`, không được áp dụng cho `thingsboard_cloud` hoặc Mosquitto Local. Không bật cho hệ thống điều khiển bơm thật khi chưa đánh giá rủi ro.

## 1. Chuẩn bị Device trên CoreIoT

Vào `https://app.coreiot.io`, chọn thiết bị `Irrigation node_01` → Manage credentials → `MQTT Basic`. Khai báo Client ID (nếu có), Username, Password. Các thông tin này là **device MQTT credentials**, không phải tài khoản đăng nhập web. Nếu CoreIoT thực tế không hỗ trợ MQTT Basic, sửa client không thể thay đổi khả năng của broker.

## 2. Cập nhật thư mục project trên Windows

Giải nén bản ZIP này thành thư mục `D:\iot-edge-gateway`, sao lưu `.env`, toàn bộ `secrets`, các file YAML tùy chỉnh và dữ liệu Docker **trước khi ghi đè**. Không xóa `gateway-data`, `tb-db` hoặc chạy `docker compose down -v`.

Mở PowerShell:

```powershell
cd D:\iot-edge-gateway
# Chỉ chạy setup nếu thiếu .env / credentials / TLS local; script không ghi đè file có sẵn.
.\scripts\setup.ps1
notepad .env
```

Trong `.env` bảo đảm:

```dotenv
GATEWAY_CONFIG_FILE=./config/demo.yaml
```

Docker Compose dùng biến `GATEWAY_CONFIG_FILE` trên **host** để bind-mount YAML; bên trong container chỉ cần `GATEWAY_CONFIG=/app/config/gateway.yaml`. Do đó `os.getenv('GATEWAY_CONFIG_FILE') == None` bên trong container là **bình thường**.

## 3. Thông tin MQTT Basic Node 1

```powershell
notepad .\secrets\platform-tokens.env
```

Bỏ dấu `#` đầu các dòng thực tế, điền credentials thật:

```dotenv
COREIOT_USERNAME_NODE_01=your_coreiot_device_username
COREIOT_PASSWORD_NODE_01=your_coreiot_device_password
COREIOT_CLIENT_ID_NODE_01=your_coreiot_device_client_id
```

Để trống Client ID nếu CoreIoT không ràng buộc và Gateway sẽ tự sinh mỗi phiên; nếu CoreIoT có Client ID đã đăng ký thì hai bên phải giống hệt nhau. Bản demo mới chỉ khai báo `node_01`, nên **không cần** credentials `node_02`.

File `config/demo.yaml` trong bản ZIP đã đặt sẵn:

```yaml
platforms:
  coreiot:
    enabled: true
    auth_type: mqtt_basic
    host: app.coreiot.io
    port: 1883
    tls: false
    token_prefix: COREIOT
```

`config/gateway.yaml` (dành cho phần cứng) cũng có `host/port/tls` này nhưng mặc định vẫn `enabled: false`, để tránh nối máy bơm thật ngoài ý muốn. Nếu triển khai thật, chỉ bật sau khi hoàn thành quy trình commissioning.

## 4. Chạy Docker, kiểm tra YAML và credentials

```powershell
cd D:\iot-edge-gateway
docker compose up -d --build --force-recreate gateway
docker compose ps
```

Xem **đường dẫn cấu hình đúng** và trạng thái credentials, **không in mật khẩu**:

```powershell
docker compose exec gateway python -c "import os; print('GATEWAY_CONFIG=',os.getenv('GATEWAY_CONFIG')); print('COREIOT_USERNAME_NODE_01=', 'SET' if os.getenv('COREIOT_USERNAME_NODE_01') else 'MISSING'); print('COREIOT_PASSWORD_NODE_01=', 'SET' if os.getenv('COREIOT_PASSWORD_NODE_01') else 'MISSING'); print('COREIOT_CLIENT_ID_NODE_01=', 'SET' if os.getenv('COREIOT_CLIENT_ID_NODE_01') else 'OPTIONAL')"
```

Xem cấu hình thực tế mà Gateway đã load:

```powershell
docker compose exec gateway python -c "from gateway.config import load; c=load(); p=c['platforms']['coreiot']; print('nodes=',[z['node_id'] for z in c['zones']]); print('coreiot=',{k:p[k] for k in ('enabled','host','port','tls','auth_type')})"
```

Kỳ vọng: `nodes=['node_01']`, `enabled=True`, `port=1883`, `tls=False`, username/password `SET`.

## 5. Chạy demo

Mở cửa sổ PowerShell thứ hai, không đóng cửa sổ Docker:

```powershell
cd D:\iot-edge-gateway
.\.venv\Scripts\python.exe scripts/run_host.py sim --config config/demo.yaml
```

Nếu Simulator đang chạy trước khi bạn sửa YAML, nhấn `Ctrl+C` ở cửa sổ Simulator rồi chạy lại. Simulator và Gateway phải dùng cùng `demo.yaml`.

## 6. Theo dõi MQTT và Latest telemetry

```powershell
docker compose logs --since=5m gateway | Select-String -Pattern 'MQTT connecting|CONNACK|PUBACK|outbox|retry|rejected|failed'
```

Ý nghĩa:

- `MQTT connecting coreiot/node_01 host=app.coreiot.io port=1883 tls=False`: cấu hình đang áp dụng đúng, **chưa** xác nhận kết nối.
- `MQTT CONNACK accepted coreiot/node_01`: MQTT broker đã chấp nhận đăng nhập.
- `MQTT CONNACK rejected ... code=...`: Broker từ chối (thường do credentials/Client ID hoặc quyền).
- `MQTT TCP/TLS connection failed`: Host/port/firewall/mạng; Paho đang thử lại.
- `MQTT PUBACK received coreiot/node_01 kind=telemetry ...`: Gateway nhận MQTT QoS 1 PUBACK, bản ghi SQLite đã được xóa.
- `MQTT PUBACK timeout` / `publish rejected locally` / `outbox retry`: Giữ nguyên bản ghi trong SQLite để gửi lại.
- `MQTT outbox progress ... pending=...`: thông tin tiến độ hàng đợi.

Mở CoreIoT → **Devices → Irrigation node_01 → Latest telemetry**, xác nhận thời gian cập nhật và các key cảm biến. `PUBACK` chỉ chứng minh broker xác nhận MQTT PUBLISH, chưa chứng minh telemetry đã được xử lý vào đúng Device; Latest telemetry vẫn là bước xác nhận cuối cùng.

Nếu vẫn trống, hãy thử gửi bằng MQTT Explorer với **cùng host/port/username/password/Client ID** và topic `v1/devices/me/telemetry` (payload: `{"temperature":29.5}`). **Ngắt MQTT Explorer** trước khi chạy Gateway để tránh hai client dùng trùng Client ID và đá kết nối của nhau.

Nếu trước đó SQLite đã tích lũy hơn 1.000 bản ghi, Gateway sẽ bắt đầu gửi lại khi nhận CONNACK. Không xóa database để khắc phục sự cố; quan sát `PUBACK` và Outbox.

## 7. Thay đổi YAML / credentials lần sau

```powershell
# Sau khi lưu config/demo.yaml hoặc secrets/platform-tokens.env:
docker compose up -d --force-recreate gateway
# Nếu thay đổi mã nguồn Python, cần build:
docker compose up -d --build --force-recreate gateway
# Nếu vừa chỉnh simulator config: dừng Ctrl+C rồi chạy sim lại.
```

Các thay đổi trong bản này **không** sửa LightGBM, SQLite schema, Edge Automation, công thức tưới, RPC handler, Mosquitto Local hoặc ThingsBoard Cloud.

## 8. Giới hạn xác minh

Kiểm thử tự động dùng các MQTT Client giả và sự kiện CONNACK/PUBACK giả; không dùng kết nối mạng đến CoreIoT hoặc Docker Desktop thật. Trong môi trường kiểm thử không có dependency `paho-mqtt`, một shim tạm thời được dùng để kiểm tra các module còn lại; **shim không nằm trong ZIP**. Việc kết nối thật phải được xác nhận trên máy Windows của bạn.
