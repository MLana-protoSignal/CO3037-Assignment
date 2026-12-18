# Bảo mật và vận hành an toàn

## 1. Threat model

Mạng local/Internet không tin cậy; PC Windows, container host và admin là trusted. MQTT traffic bridge–broker và gateway–broker dùng TLS với CA tự tạo, verify hostname, password riêng hai role, ACL publish/subscribe tối thiểu, không anonymous. Broker 8883 chỉ bind 127.0.0.1, DB không publish port; ThingsBoard UI 8080 chỉ loopback, TB MQTT 1883 chỉ trong Docker network. ThingsBoard Cloud kết nối TLS với CA system hoặc CA được cung cấp; CoreIoT có ngoại lệ MQTT Basic TCP/1883 không TLS theo yêu cầu thử nghiệm, token riêng cho ThingsBoard Local/Cloud và MQTT Basic username/password riêng mỗi CoreIoT zone. Không gọi cloud bằng username/password tenant admin runtime. Đây không phải mTLS: mật khẩu xác thực client, cert xác thực broker. TB local MQTT internal plaintext trên private Docker network; root/container host có thể truy cập, cần siết network nếu nhiều workload không tin cậy. ESP-NOW/UART phải bảo mật trong firmware, TLS không che phần radio.

## 2. Secrets

`setup.py` tạo mật khẩu ngẫu nhiên và chứng chỉ. `.env` và `secrets/` thuộc `.gitignore`. Trên Windows, dùng NTFS ACL để giới hạn người có quyền đọc hai nơi này. Docker admin có thể đọc biến môi trường của container. Giới hạn người được cấp quyền điều khiển trên ThingsBoard/CoreIoT.

Cert server 825 ngày, CA 10 năm; script không ghi CA private key. Khi rotate: dừng hệ thống an toàn, backup rồi xóa cả bộ `secrets/tls/{ca.crt,server.crt,server.key}`, chạy setup.py, restart broker/gateway/host bridge, cập nhật CA trust đầy đủ; không bỏ verify cert. Đổi MQTT passwords trong `.env` đồng thời recreate broker và gateway, restart host. Đổi access token trong Platform Credentials và cập nhật platform-tokens.env, recreate gateway. Nếu đổi PostgreSQL password phải đổi role trong database đã tồn tại, không chỉ env var. Bật Windows Firewall, BitLocker nếu có, patch Docker Desktop/OS, review images.

## 3. Truy cập từ xa

Khuyến nghị Tailscale/WireGuard. Chỉ cài khi owner được phép trên mạng. Tailscale Serve hỗ trợ proxy HTTPS trong tailnet, không dùng Funnel/public Internet. Cài Tailscale Windows từ nguồn chính thức, login tài khoản dự án, bật MagicDNS + HTTPS certs nếu cần, thiết lập ACL/grants chỉ các thành viên được phép tới gateway. Khi TB chạy localhost:8080, ví dụ (kiểm tra `tailscale serve --help` cho version của bạn):

```powershell
tailscale serve --bg http://127.0.0.1:8080
tailscale serve status
```

Mở HTTPS URL được Tailscale báo từ thiết bị khác trong tailnet. Vẫn đăng nhập ThingsBoard, không dùng VPN làm thay authentication. Không expose broker, DB, container API hoặc mở port forwarding router. Không chạy `tailscale funnel`. Có thể dùng WireGuard + reverse proxy HTTPS private thay thế; cần admin cấu hình firewall và cert. Khi dừng remote: `tailscale serve reset`. Thử truy cập từ user không thuộc ACL để xác nhận bị từ chối. Không cấu hình VPN tự động trong code vì phụ thuộc account/mạng thực tế.

## 4. Authorization & replay

ThingsBoard/CoreIoT phân quyền user qua Tenant Admin/Customer/role tùy CE/PE. Gateway nhận Device RPC nhưng payload thường không có identity của user; nó biết nguồn platform/zone, không biết user thật. Do đó hãy tạo dashboard read-only riêng (chart/latest/alarms), chỉ grant control dashboard & device RPC cho operator tin cậy toàn farm. `readAllSensors` có thể thao tác mọi zone và kích hoạt AUTO, không dùng control dashboard cho tenant không được quyền mọi zone. Chỉ lệnh từ ThingsBoard Local được phép reset an toàn hoặc huấn luyện lại AI. Cấu hình version CAS tránh overwrite. RPC non-safety cần issued_at_ms + nonce, chống replay trong cửa sổ, dedup ID theo connection; tắt persistent RPC. Stop bỏ freshness để ưu tiên fail-safe. Các command MQTT non-retained, TTL 4s, bridge session + dedupe, firmware TTL/dedupe/timer bắt buộc. Không dùng MQTT token của gateway để cho client trực tiếp điều khiển bơm.

## 5. Physical safety và availability

Mất internet chỉ ảnh hưởng sync, local hoạt động. Mất broker/COM/ESP-NOW có thể làm lệnh stop không đến nơi, gateway hiển thị unknown và disarm; firmware tự off theo timer/watchdog, dùng E-stop vật lý. PC không sleep/hibernate khi chạy; UPS nếu cần. Giới hạn tài nguyên queue/outbox nhưng disk full có thể làm process fail; theo dõi dung lượng Docker disk, OS, logs/outbox. Cài retention TB theo chính sách TB riêng (SQLite retention không tự xóa PostgreSQL time series). Không tuyên bố SLA, HA hoặc functional safety. Hardware wiring/AC protection không được xác minh.

## 6. Backup

Dừng gateway và broker an toàn trước backup SQLite volume (`gateway-data`, lưu WAL/SHM cùng database hoặc dùng sqlite backup API); backup Postgres đúng phương pháp `pg_dump` trong container, credentials không ghi vào file công khai. Export dashboard/rules. Backup config và dataset có version/hash, không backup bí mật lên cloud không mã hóa. Restore trước khi nối thiết bị, mode OFF mặc định. Giữ env/secrets riêng mã hóa; không xóa volume để troubleshoot nếu chưa backup.

## v1.1: quyền sửa công thức

Nền tảng kiểm soát quyền gửi `setIrrigationFormula`. Gateway kiểm tra nguồn, revision, phạm vi số, thời điểm phát và nonce. Cập nhật thành công đưa vùng về OFF và hủy ngân sách tưới hiện tại. Các giới hạn vận hành trong YAML được kiểm tra riêng.

## CoreIoT MQTT Basic

`secrets/platform-tokens.env` nằm trong .gitignore, không được commit. Đây là device credentials, khác Tenant Admin web account. Mỗi node dùng username/password/client ID riêng. Khi `tls: true`, CoreIoT vẫn xác minh chứng chỉ. Khi `tls: false` (TCP/1883), MQTT Basic credentials và payload truyền không mã hóa qua Internet; đây là ngoại lệ thử nghiệm, không bật mặc định cho phần cứng thật. Xem `COREIOT_PLAINTEXT_1883.md`. Thay đổi credentials phía CoreIoT và secrets trên Windows đồng thời, sau đó recreate `gateway`; không cần đổi MQTT local. Không in `docker compose config` công khai, vì secrets có thể lộ.
