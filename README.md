# Hướng dẫn tạo widget cho tác vụ RPC
## 1. Thêm widget mới vào thư viện widget

Widgets library → Add new widget → Create new widget → Control widget

---

## 2. Thêm giao diện ô và nút nhấn

Ở tab  CSS, copy toàn bộ code từ file RPC_widget.css và thay thế toàn bộ code cũ trong tab CSS bằng code mới vừa copy.

---

## 3. Chỉnh sửa giao diện widget

Ở tab HTML, copy toàn bộ code từ file RPC_widget.html và thay thế toàn bộ code cũ trong tab HTML bằng code mới vừa copy.

---

## 4. Chỉnh sửa tác vụ widget

Ở tab Javascript, copy toàn bộ code từ file RPC_widget.js và thay thế toàn bộ code cũ trong tab Javascript bằng code mới vừa copy.

---

## 5. Chỉnh sửa trong tab Settings form

Ở tab Settings form, click vào phần Import form from JSON, copy toàn bộ code từ file RPC_widget_settings_form.json và dán vào JSON content và sau đó click Import. Ngoài ra, người dùng có thể đưa file RPC_widget_settings_form.json lên tab Settings form thông qua ô JSON file thay vì phải nhập trong JSON content.

---

## 6. Ghi chú

 - Khi chỉnh sửa widget, người dùng có thể vào tab Widget settings để chỉnh sửa yếu tố ngoài lề của widget.  
 - Sau khi chỉnh sửa xong, người dùng nhập tên cho widget rồi nhấn save để lưu hoặc save as để lưu thành phiên bản mới.
 - Widget này cho phép người dùng nhập thời gian của máy bơm và sau đó gửi về cho device thông qua RPC. Đồng thời, widget sẽ hiển thị các trạng thái được phản hồi về server mỗi lần gọi RPC.
 - Để thuận tiện khi thêm RPC widget, người dùng có thể làm theo các bước sau: Widgets library → Add new widget → Import widget → Tải file iot_assignment_rpc_controller.json. Sau khi thực hiện các bước này, người dùng sẽ có 1 widget hoàn toàn mới mang tên "IoT Assignment RPC Controller" với chức năng và cài đặt như các chỉnh sửa ở phía trên.

---