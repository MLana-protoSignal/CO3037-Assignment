# Hướng dẫn thiết lập và sử dụng Rule chain
## I. Thiết lập giao diện rule chain
### 1. Thiết lập sơ bộ giao diện tổng quát

![Giao diện tổng quát](Overview.png)
Vì khi xuất toàn bộ rule chain ra file JSON, mật khẩu của email được dùng để gửi cảnh báo đến người dùng bị lộ ra, điều này gây nguy hiểm cho người làm hệ thống, dễ bị đánh cắp danh tính. Do đó, thay vì chia sẻ file JSON đơn giản, nhóm quyết định chỉ đưa ra những thông tin liên quan đến thiết lập rule chain của project.  
Người dùng tiến hành tạo node và thiết lập luồng xử lý như trong ảnh về Giao diện tổng quát. Giao diện tổng quát được tham khảo ban đầu từ hướng xử lý của Root Rule Chain có sẵn trong hệ thống và phát triển thêm các tính năng cho phù hợp với project.  

---

### 2. Thiết lập từng node

 - Cấu hình cơ bản của mỗi node trong rule chain được đưa ra đầy đủ trong folder Setup UI, với những node không có trong folder này, các node đó sẽ được giữ lại cấu hình mặc định khi được tạo ra. 
 - Với những node xử lý đòi hỏi code JavaScript, folder Setup JavaScript chứa toàn bộ code JavaScript cần thiết của mỗi node dành cho việc phân loại và xử lý dữ liệu. 
 - Với các node to email, các node này đảm nhiệm vai trò soạn thảo email để cho node send email tiến hành gửi email, các node này được cung cấp body email là dạng HTML, mỗi node to email sẽ có một đoạn code HTML riêng và được toàn bộ code HTML ấy được lưu trong folder Setup HTML.  

---

### 3. Lưu ý

 - Mỗi node create alarm sẽ tạo 1 Alarm type khác nhau. Tương tự cho các node clear alarm. Điều này đảm bảo trong 1 trường hợp không có quá 1 alarm tồn tại và alarm đó sẽ không bị clear với node clear alarm của nhánh khác.  
 - Password của node send email là password được tạo từ Google App Password, điều này đảm bảo hệ thống chỉ có 1 số quyền nhất định chứ không có toàn quyền sử dụng email, tuy nhiên, nếu password này bị lộ, sẽ rất dễ bị kẻ xấu lợi dụng.  
 - Với mỗi email được gửi, đường dẫn vào dashboard sẽ dẫn người dùng thẳng tới dashboard của project, các thiết bị hay gateway không can thiệp vào đường dẫn này được, chỉ có thay đổi phần code HTML của mỗi node to email mới có thể đưa người dùng đến 1 dashboard khác.

---

## II. Thử nghiệm rule chain
### 1. Chạy thử nghiệm rule chain

Để chạy thử nghiệm rule chain, người dùng chỉ cần chạy file test_alarm.py để kiểm tra luồng xử lý và hoạt động của từng cụm. Tuy nhiên, trước khi chạy thử nghiệm, người dùng cần kiểm tra lại access token của device và email để gửi cảnh báo. Lệnh terminal trên hệ điều hành Windows để chạy thử nghiệm:  
```text
python test_alarm.py
```

---

### 2. Các kịch bản thử nghiệm

Mục đích chính của các kịch bản là thử nghiệm xem rule chain có hoạt động đúng theo yêu cầu đã đề ra hay không, các kịch bản này bao gồm:
 - Gửi thiếu 1 telemetry (1 trường hợp)
 - Có duy nhất 1 telemetry vượt ngưỡng (3 trường hợp cho 3 telemetry)
 - Có duy nhất 2 telemetry vượt ngưỡng (3 trường hợp cho 3 cặp telemetry)
 - Tất cả telemetry đều vượt ngưỡng (1 trường hợp)
 - Không có telemetry nào vượt ngưỡng, không có lỗi định dạng và không gửi thiếu telemetry (Gửi bình thường - 1 trường hợp)

---

### 3. Phân tích rule chain

1. Các email cảnh báo được gửi về theo thứ tự được thiết lập chứng tỏ phần gửi email đã hoạt động đúng như yêu cầu, thứ tự đúng được gửi về:
 - TELEMETRY ERROR  
 - TEMPERATURE HIGH  
 - HUMIDITY LOW  
 - SOIL MOISTURE LOW  
 - TEMPERATURE HIGH AND HUMIDITY LOW  
 - TEMPERATURE HIGH AND SOIL MOISTURE LOW  
 - HUMIDITY LOW AND SOIL MOISTURE LOW  
 - ALL TELEMETRY EXCEED THRESHOLD  
2. Trong phần Alarms của Core IoT, các Alarm phải được clear hết, đồng thời, mỗi alarm chỉ được phép tồn tại không quá 10 giây, nếu đáp ứng điều này, chứng tỏ phần create alarm và clear alarm đã hoạt động đúng theo yêu cầu. Thứ tự alarm được tạo ra và clear sẽ tương tự như thứ tự email được gửi đi.  
3. Kiểm tra Additional info của mỗi alarm, nếu như Additional info hiển thị đúng thông tin cảnh báo và vượt ngưỡng, chứng tỏ phần phân loại trường hợp sai định dạng và vượt ngưỡng đã hoạt động đúng yêu cầu.
