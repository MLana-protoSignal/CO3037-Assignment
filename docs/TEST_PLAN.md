# Kiểm thử

## 1. Unit tests và ML offline

Trong Windows PowerShell tại thư mục gốc (môi trường dev riêng tránh thay deps của host nếu muốn):

```powershell
py -3.12 -m venv .venv-dev
.\.venv-dev\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv-dev\Scripts\python.exe -m pytest -q
.\.venv-dev\Scripts\python.exe scripts/check_ai.py --output ai-evaluation.json
```

Tests `test_ai` dùng CSV gốc 16.411 dòng. Nếu thay CSV, cập nhật fixture assertions cho dataset mới hoặc chạy tests còn lại riêng. Không có test cần Internet, device, docker daemon; test gateway gọi simulator in-process với fake clock và queue, không phải MQTT end-to-end. Test asset kiểm tra JSON/YAML/TLS, không chứng minh UI import thật.

## 2. Integration checklist (Docker Desktop + simulator)

| ID | Thao tác | Kỳ vọng |
|---|---|---|
| I01 | Chạy setup/compose config, build, install TB, provision | containers healthy, 2 devices + dashboard; MQTT TLS, không default passwords sau setup |
| I02 | simulator 2 nodes, OFF | Local nhận số đo mới, 2 zones độc lập, ACK OFF, Cloud nếu bật nhận snapshot |
| I03 | Read Sensors Now trong OFF | dữ liệu mới request_id trùng, sample_ts đổi trước chu kỳ, pump không ON |
| I04 | AUTO với điều kiện khô, training READY | PUMP_ON finite pulse, actual ACK, timer OFF, cooldown, không tưới liên tục |
| I05 | MANUAL yêu cầu 100s hoặc trong cooldown | từ chối; pump không bật |
| I06 | E-stop đang ON | stop request, ACK OFF, latch tồn tại qua reboot; reset admin yêu cầu OFF |
| I07 | restart gateway / retrain với CSV thiếu | status FAILED, AUTO blocked, manual nếu safe; node vẫn giám sát |
| I08 | --drop-ack | không arm nếu startup ACK thiếu, timeout fault; không nhận state giả |
| I09 | --offline-node | sau timeout offline UNKNOWN, không tưới, event đến platforms |
| I10 | tắt Internet khi local simulator/Cloud đã kết nối | local AUTO + dashboard hoạt động; outbox tăng; restore internet -> flush per dest, không replay pump |
| I11 | sửa profile cả local và cloud từ cùng revision | một thành công, request cũ conflict, 2 dashboard sync, mode OFF |
| I12 | gửi duplicate RPC nonce hoặc issued_at_ms cũ | phản hồi replay/expired; không gửi lệnh ON |
| I13 | thử MQTT anonymous/wrong password/topic sai role | broker từ chối; cert hostname mismatch từ chối |
| I14 | ReadAll trong khi 1 node mất kết nối | kết quả riêng từng node, timeout/partial fail, không block nhận telemetry |
| I15 | Native notifications config + Send notification / unplug node | event telemetry + alarm + notification thực trong UI |
| I16 | truy cập qua VPN | HTTPS tailnet only; user không có quyền không thể gửi RPC |
| I17 | stop/start containers | volume history/revision/latch/outbox còn, mode OFF, train lại |

| I18 | Công thức ra 40s, cap 15s, sensor tiếp tục cần tưới | Lệnh 15/15/10s, ACK/OFF và cooldown giữa các pulse |
| I19 | Sửa S/h/Q/k ở local và CoreIoT, thử tài khoản thiếu quyền RPC và revision cũ | Nền tảng chặn tài khoản thiếu quyền, gateway chặn revision cũ và đưa vùng về OFF khi lưu thành công |
| I20 | Dữ liệu không còn cần tưới, E-stop hoặc quota hết giữa kế hoạch | Không cấp thêm pulse, hủy phần còn lại |

I01–I20 **chưa chạy trong môi trường tạo project**. Dùng `scripts/smoke_rpc.py` sau setup để xác minh request-response thực. Kiểm tra `docker compose logs`, Latest telemetry, profile attributes, event list. Không coi dashboard import đã thành công nếu chỉ nhận HTTP 200; mở dashboard, thử widget và chart.

## 3. Commissioning trên phần cứng (tải giả trước)

- Xác minh hard OFF lúc nguồn lên/reset, relay polarity, watchdog, timer hết hạn độc lập khi rút cáp/PC chết, không replay ON khi reboot/radio reconnect. Spurious ACK/reordered frames không được kích relay. Kiểm tra E-stop vật lý.
- Cảm biến DHT20 đúng đơn vị, soil ADC hiệu chuẩn khô/ướt; `MOI` trong CSV và thực tế có cùng ý nghĩa/scale. Xác nhận nhãn 0/1, dataset representativeness, đánh giá threshold 0.5 theo DOCX và false positive/false negative. Đo thực nghiệm theo từng cây/đất/giai đoạn độc lập với training. Test độ ẩm giới hạn, sensor bị rút, báo sensor lỗi.
- Bảo vệ điện, cạn nước, quá nhiệt, quá dòng, relay stuck, nguồn/pump flow, tổng nước mỗi giờ, áp lực/van. Firmware cap cứng độc lập Gateway. Đặt timeout phù hợp latency ESP-NOW thực. Chỉ bật `commissioned:true` sau sign-off và quan sát với tải thật có giám sát.
