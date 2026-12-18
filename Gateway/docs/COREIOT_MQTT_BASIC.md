# CoreIoT MQTT Basic — thay Access Token cho riêng CoreIoT

## Mô hình

Local ThingsBoard và ThingsBoard Cloud giữ `ACCESS_TOKEN`. Riêng CoreIoT dùng MQTT v3.1.1 CONNECT có `username`, `password`, và `client_id` tùy cấu hình **device credentials**. KHÔNG phải HTTP Basic (Authorization header) và cũng không phải mật khẩu đăng nhập dashboard.

- Dữ liệu gửi: `v1/devices/me/telemetry`, `v1/devices/me/attributes`.
- RPC: `v1/devices/me/rpc/request/+` và `v1/devices/me/rpc/response/<request_id>`.
- Mỗi zone tương ứng một device và một MQTT connection độc lập.
- Không thay đổi MQTT Broker nội bộ/Mosquitto và cơ chế store-and-forward.

## Trên CoreIoT

1. Xác nhận phiên bản CoreIoT của bạn hỗ trợ **Device → Manage credentials → MQTT Basic** (một số bản dựng có thể khác ThingsBoard CE).
2. Chọn MQTT Basic trên từng `Irrigation node_XX`, khai báo username/password và Client ID tùy chọn. Khai báo Client ID bắt buộc trong secrets nếu server ràng buộc Client ID.
3. Không dùng tenant login/password làm device username/password. Dùng username riêng từng node.
4. Bản thử nghiệm hiện dùng `app.coreiot.io:1883` không TLS, theo yêu cầu của người vận hành. Xem `docs/COREIOT_PLAINTEXT_1883.md` trước khi triển khai.

## Trên Windows

Chạy lại `scripts/setup.ps1`: script sẽ tạo `secrets/platform-tokens.env` nếu chưa có và **không ghi đè** file đang sử dụng. Thêm cho mỗi zone:

```dotenv
COREIOT_USERNAME_NODE_01=my_username_01
COREIOT_PASSWORD_NODE_01=replace_with_real_password
COREIOT_CLIENT_ID_NODE_01=my_client_id_01
COREIOT_USERNAME_NODE_02=my_username_02
COREIOT_PASSWORD_NODE_02=replace_with_real_password
COREIOT_CLIENT_ID_NODE_02=my_client_id_02
```

Nếu không cần Client ID riêng, xóa/để trống biến tương ứng; Gateway tạo Client ID riêng cho kết nối hiện tại. Đặt `platforms.coreiot.enabled: true`, `auth_type: mqtt_basic`, `host`, `port`, `tls: false` với port 1883 trong YAML tương ứng (`gateway.yaml` hoặc `demo.yaml`). Ngoại lệ không TLS chỉ áp dụng cho CoreIoT, không áp dụng ThingsBoard Cloud.

```powershell
docker compose up -d --build --force-recreate gateway
docker compose logs --tail=80 gateway
```

Nếu warning `missing MQTT Basic credentials`, kiểm tra tên biến, file secrets và chọn đúng YAML (đừng đăng password vào log). Nếu broker trả authentication rejected, kiểm tra credential type, username/password/Client ID và MQTT host, sau đó chứng chỉ TLS. Sử dụng thử bằng Node giả trước. Nếu CoreIoT không hỗ trợ MQTT Basic device credentials trên phiên bản đang dùng, cần làm việc với quản trị viên CoreIoT để bật chức năng đó; không đổi ngược sang Access Token mà không có quyết định của nhóm.

## Provisioning Dashboard

`provision_platform.py --target coreiot --url https://...` yêu cầu tài khoản Tenant Admin REST để tạo/tìm devices, nhưng sẽ chỉ kiểm tra type `MQTT_BASIC` và **không đọc/đổi mật khẩu**. Nếu thiết bị mới mặc định Access Token, script sẽ dừng với hướng dẫn chọn MQTT Basic trong CoreIoT UI; chọn xong chạy lại. Không dùng `--url` với địa chỉ MQTT broker.

## Giới hạn kiểm thử

Unit test xác nhận logic lựa chọn username/password/client ID, giữ token các platform khác, cho phép CoreIoT TCP/1883 không TLS, vẫn bắt buộc TLS cho ThingsBoard Cloud, và skip khi thiếu credentials. Không có kết nối CoreIoT thật/Windows Docker trong môi trường kiểm thử. Phải xác nhận trên instance CoreIoT thật.

## Cập nhật cấu hình v1.1 TCP/1883

Quy trình Windows, chẩn đoán log CONNACK/PUBACK và kiểm thử được viết trong [`COREIOT_PLAINTEXT_1883.md`](COREIOT_PLAINTEXT_1883.md). MQTT Basic không TLS truyền username/password không mã hóa qua Internet; chỉ sử dụng trong thử nghiệm theo yêu cầu.
