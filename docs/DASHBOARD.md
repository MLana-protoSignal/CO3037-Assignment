# ThingsBoard Local, CoreIoT và ThingsBoard Cloud

## 1. Tạo thiết bị và token

Script `scripts/provision_platform.py` dùng tenant REST login, `GET /api/tenant/devices?deviceName=...`, `POST /api/device`, `GET /api/device/{id}/credentials`, `POST /api/widgetType`, `POST /api/dashboard`. Cần Tenant Admin. Đây là code triển khai theo REST API và schema ThingsBoard hiện tại; môi trường tạo project không chạy ThingsBoard thực tế để xác nhận script trên CE 4.3.1.8/CoreIoT. Luôn có hướng dẫn manual nếu version khác.

Nếu không dùng script, Devices → Add device cho mỗi YAML node, ví dụ `Irrigation node_01`, chọn device profile Irrigation (tạo profile nếu chưa có), transport default MQTT, credentials ACCESS_TOKEN. Gateway dùng 1 client/token mỗi node nên **không** cần check Is gateway. Giữ token riêng trên từng platform. Điền vào `secrets/platform-tokens.env`:

```dotenv
LOCAL_TOKEN_NODE_01="<token-local-01>"
LOCAL_TOKEN_NODE_02="<token-local-02>"
TB_CLOUD_TOKEN_NODE_01="<token-tb-cloud-01>"
TB_CLOUD_TOKEN_NODE_02="<token-tb-cloud-02>"
```

CoreIoT dùng MQTT Basic: lưu `COREIOT_USERNAME_NODE_xx`, `COREIOT_PASSWORD_NODE_xx` và (nếu cần) `COREIOT_CLIENT_ID_NODE_xx` trong `secrets/platform-tokens.env`, KHÔNG dùng COREIOT_TOKEN. Xem `docs/COREIOT_MQTT_BASIC.md`. Không để placeholder thật. Không trộn chung token. Tên environment theo `token_prefix` và node_id uppercase, ký tự `-` đổi `_`. Restart/recreate gateway nếu tokens đổi. `--devices-only` chỉ làm phần thiết bị/token. Mỗi lần provision mặc định tạo dashboard mới; dùng `--dashboard-id <id>` chỉ khi muốn ghi đè đúng dashboard đang quản lý.

## 2. Custom widget thủ công

Nếu script tạo dashboard thất bại hoặc CoreIoT khác version:

1. Tenant admin → Resources → Widgets library → chọn/tạo widget bundle `Irrigation`, chọn Create new widget → Control/RPC widget. Tên `Smart Irrigation Control`.
2. Dán `thingsboard/widget.html` vào tab HTML, `widget.css` vào CSS, `widget.js` vào JS/controller. Không paste JSON vào JS. Save. Nếu UI hỗ trợ import Widget Type JSON, thử `widget-type.json`; type export format có thể khác. Mã nguồn ba file là fallback chính.
3. Nếu Settings form có JSON import, tạo hai setting `nodeName` (text) và `localAdmin` (boolean/switch); mặc định false. Local dashboard admin có thể bật localAdmin trong settings. Nếu bản cũ không có Settings form, chỉnh `ctx.settings` hoặc hardcode `s.localAdmin = true` **chỉ bản widget local**, không dùng cloud. Phân quyền gửi RPC trên nền tảng. `localAdmin` chỉ điều khiển việc hiện nút.
4. Dashboards → Add dashboard → Edit → Entity aliases → Add alias `node_01`, filter Single entity → Device → chọn `Irrigation node_01`. Làm tương tự node_02. Add widget từ library; Target device chọn alias tương ứng, settings nodeName. Mỗi vùng có một panel.
5. Thêm Timeseries chart widget (native) và chọn alias, keys `temperature`, `air_humidity`, `soil_moisture`; chọn timewindow 1h/24h. Thêm latest values card cho `event_type`, `event_message`, `node_online`, `sample_ts`, `ai_status`, `pump_state_known`, `pump_state`, `fault`. Native chart cho phép xem lịch sử đã đồng bộ ngay cả khi gateway mất mạng. JSON dashboard-template chỉ là mẫu layout với UUID giả, thay entity aliases IDs trước import; không dùng trực tiếp như dashboard sản xuất.
6. Save, thử getStatus, Read Sensors Now (OFF) rồi verify sample_ts đổi. Chỉ dùng simulator để thử AUTO/MANUAL. Widget đọc getStatus mỗi 10s nhưng không đo cảm biến; Read Sensors Now mới gửi lệnh đo. `getOptions` nạp option từ model; tổ hợp cây/đất/giai đoạn chưa có trong data bị từ chối. Dùng `Lưu cấu hình` + revision; cập nhật từ Cloud và Local có xung đột rõ ràng. Sau lưu profile, zone OFF.

Nếu custom widget bị khóa ở CoreIoT, dùng RPC debug terminal hoặc custom control action gửi đúng method và params runtime; **không** dùng persistent RPC, không hardcode nonce/time trong nút. `READ_SENSORS` có thể kích hoạt AUTO; RPC `readSensors` phải có timestamp ms mới và nonce mới. Widget JS sinh hai trường đó. Ví dụ dùng custom button JS:

```javascript
const p = {issued_at_ms: Date.now(), nonce: crypto.getRandomValues(new Uint32Array(4)).join('_')};
self.ctx.controlApi.sendTwoWayCommand('readSensors', p, 15000).subscribe(r => console.log(r));
```

Control API theo ThingsBoard docs, nếu CoreIoT khác dùng widget editor/API version tương ứng. RPC read timeout 10s, dashboard timeout 15s. Lệnh read all trả map từng node; dùng single tenant operator được quyền toàn bộ farm.

## 3. Native alarm/notification (cấu hình bước riêng, không cần Internet cho Local)

Gateway tạo history và telemetry ngay khi xảy ra event, `event_type`, `event_message`, `event_ts`, trạng thái hiện tại. Để nó thành alarm trong nền tảng (bell/Alarms UI), phải tạo Alarm rule/notification; gửi MQTT telemetry không tự tạo native alarm. Thực hiện trên cả ThingsBoard và CoreIoT:

- Tạo profile Irrigation dành riêng các devices. ThingsBoard CE: Alarms → Alarm rules → Add rule, entity Device profile Irrigation (hoặc từng Device). Argument là Latest telemetry, chọn key/các điều kiện bên dưới. Với CoreIoT phiên bản cũ: Device Profiles → Alarm rules hoặc Rule Engine, tùy UI. Không sửa root rule chain đang dùng cho project khác mà chưa backup. Profile chỉ áp dụng entities bạn sở hữu.

| Alarm type | Điều kiện tạo | Clear / severity gợi ý |
|---|---|---|
| Irrigation link | `node_online == false` | `node_online == true`; MAJOR |
| Irrigation fault | `fault != 'NONE'` (type String) | `fault == 'NONE'`; CRITICAL |
| AI training | `ai_status == 'FAILED'` | `ai_status == 'READY'`; MAJOR |
| Sensor stale | `sensor_fresh == false` và node_online true | `sensor_fresh == true`; WARNING, có grace period startup |
| AI input out-of-domain | `anomaly != 'NONE'` | `anomaly == 'NONE'`; WARNING |
| Emergency stop | `emergency_stop == true` | `emergency_stop == false`; CRITICAL |
| Operator notification | `event_type == 'user_notification'` | acknowledge/clear thủ công; WARNING |
| Pump on/off event | `event_type == 'pump_on'` / `pump_off` | nếu cần alarm event, acknowledge/clear thủ công; INFORMATION qua event feed hoặc WARNING tùy hệ thống |

Trong Notifications → Notification rules (nếu phiên bản hỗ trợ) chọn trigger Alarm created, target Tenant Admin/operator, channel platform notification. Bật rule dùng đúng Alarm type. Add widget Alarm table/notification center vào dashboard. Sự kiện pump on/off/user_notification là event, **không** mặc định bất thường; nếu cần thông báo mỗi lần, dùng rule chain kiểm tra `event_type` chỉ trong message hiện tại, gửi notification/raise update với `event_ts` (không trigger trên telemetry snapshot thường). Khi replay backlog sau offline, alarm/notification có thể đến trễ; xem event_ts, chống gửi lặp theo (node,event_ts,event_type) nếu nền tảng có dedup. CoreIoT version có giới hạn chức năng khác nhau; kiểm tra notification docs. Native alarm rule không nằm trong provision script do schema 4.x và CoreIoT version khác nhau.

## 4. Kiểm thử RPC thực

```powershell
.\.venv\Scripts\python.exe scripts/smoke_rpc.py --node node_01
.\.venv\Scripts\python.exe scripts/smoke_rpc.py --node node_01 --read
```

Tùy chọn --read chỉ khi OFF và đã ngắt nguồn bơm hoặc simulator. Script dùng REST two-way RPC, tạo nonce + pair thời gian. Kết quả không thành công kiểm tra token, device state, logs, client clock, bridge, firmware ID, cooldown. `readAllSensors` phải được test partial timeout. Test notification qua widget `Gửi thông báo` rồi Latest telemetry và Alarms/Notifications. Khi Cloud không bật, local vẫn hoạt động.

## 5. Irrigation Configuration (v1.1)

Trên Local hoặc CoreIoT, nhấn **Nạp công thức**, nhập S (dm²), h (dm), Q (L/s), k (mặc định 0.1) rồi nhấn **Lưu công thức (OFF)**. Gateway kiểm tra revision, lưu SQLite, đồng bộ attributes và đưa zone về OFF. Nếu conflict, nạp lại công thức và hồ sơ cây trồng trước khi sửa. Tài khoản cần được nền tảng cấp quyền gửi RPC.

Cập nhật widget lên `irrigation_control_v11` bằng provision script hoặc thay cả HTML/CSS/JS. Tạo dashboard mới mặc định; `--dashboard-id` chỉ dùng sau khi export backup. Giao diện mới hiển thị lượng nước đề xuất, thời gian tính mới nhất, ngân sách kế hoạch và số giây chưa cấp lệnh. Số này không phải phép đo lượng nước thực. Native role permissions phải thiết lập ở từng platform; MQTT RPC không cung cấp identity người dùng cho Gateway. Xem SECURITY.md.
