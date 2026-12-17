# Hướng dẫn tạo Dashboard
## I. Tạo Dashboard thủ công

Điều kiện tiên quyết cần phải có trước khi thiết kế Dashboard:
 - Trong hệ thống có device profile mang tên "Assignment - IoT project - DeviceProfile" được thiết lập như trong folder DeviceProfile.  
 - Trong hệ thống có widget mang tên "IoT Assignment RPC Controller" được thiết lập như trong folder RPC_widget.  
 - Các thiết bị sử dụng device profile "Assignment - IoT project - DeviceProfile" muốn hiển thị trên dashboard phải được public.

---

### 1. Thiết lập các dashboard state

Người dùng thực hiện các bước: Edit mode → Manage dashboard states (Hiển thị trên giao diện chỉnh sửa là States) → Thiết lập các state theo hình ở trong folder Dashboard states. IoT Assignment - Dashboard được dùng làm Root state, state (Giao diện) mà người dùng tiếp cận đầu tiên khi họ truy cập vào dashboard (Hay gọi là giao diện trang chủ). DeviceControl là state (Giao diện) được dùng dành cho các tác vụ xem giá trị cảm biến được cập nhật và điều khiển bơm của riêng mỗi thiết bị, người dùng truy cập vào state này bằng cách nhấn vào 1 thiết bị trên Entities table.

---

### 2. Thiết lập các entity alias

Người dùng thực hiện các bước: Edit mode → Entity aliases (Hiển thị ở phía trên bên nửa phải của giao diện chỉnh sửa) → Thiết lập các entity alias theo hình ở trong folder Entity aliases. IoT Assignment Alias là alias chứa các thiết bị cùng sử dụng device profile mang tên "Assignment - IoT project - DeviceProfile", alias này chỉ được dùng ở state IoT Assignment - Dashboard để quản lý chung cho các thiết bị. IoT Assignment Selected Device là alias tự động lấy thông tin của thiết bị đang được truyền vào state hiện tại của Dashboard, alias này chỉ được dùng ở state DeviceControl để quản lý riêng từng thiết bị.

---

### 3. Chỉnh sửa tác vụ widget

Người dùng thực hiện các bước: Edit mode → Thiết lập và chỉnh sửa các widget theo hình ở trong folder Widget settings. Người dùng thực hiện chuyển đổi qua lại giữa 2 state của Dashboard để chỉnh sửa và thiết lập các widget. Lưu ý với các tác vụ action quan trọng:
 - Ở state IoT Assignment - Dashboard, khi thiết lập Entities table, người dùng buộc phải thêm 1 action mới mang tên SelectDevice. Action này cho phép người dùng di chuyển từ state IoT Assignment - Dashboard sang state DeviceControl bằng cách nhấn vào 1 thiết bị được hiển thị. Do đó, Action source phải là "On row click", Action phải là "Navigate to new dashboard state" và Target dashboard state phải là "DeviceControl". Tuy nhiên, State entity parameter name phải giống với thiết lập State entity parameter name của alias IoT Assignment Selected Device, "By default" mặc dù là mặc định của mục này nhưng người dùng vẫn phải tự nhập "By default" để có thể liên kết giữa action này và alias IoT Assignment Selected Device để trỏ đến state quản lý riêng của thiết bị.  
 - Ở state DeviceControl, Action button là công cụ quan trọng để người dùng chuyển từ state DeviceControl sang IoT Assignment - Dashboard. Do đó, người dùng cần lưu ý set up kĩ phần này, nếu không Action button sẽ không hoạt động đúng như yêu cầu.

---

### 4. Chỉnh sửa layout cho hiển thị trên máy tính (Default) và điện thoại di động (Mobile (xs))

Người dùng thực hiện các bước: Edit mode → Chọn state Default (State IoT Assignment - Dashboard) → Manage layouts (Hiển thị trên giao diện chỉnh sửa là Layouts) → Thiết lập các layout theo hình ở trong folder Dashboard layouts → Chọn state devicecontrol (State DeviceControl) → Manage layouts (Hiển thị trên giao diện chỉnh sửa là Layouts) → Thiết lập các layout theo hình ở trong folder Dashboard layouts. Sau khi thực hiện các bước theo yêu cầu, người dùng có thể đổi layout ở bên phải mục Manage layouts để tiến hành căn chỉnh kích thước các widget cho phù hợp với người dùng. Đây là phần phụ thuộc vào thẩm mĩ và căn chỉnh của người chỉnh sửa, người dùng có thể tham khảo layout của project trong folder Overview. Layout Default là phần layout dành cho việc hiển thị trên màn hình laptop thông thường, phù hợp với cá nhân sử dụng laptop. Layout Mobile (xs) là layout dành cho việc hiển thị trên màn hình điện thoại thông minh. Lưu ý, với Mobile (xs), người dùng buộc phải đổi View format sang "Grid" thì mới có thể kéo dãn các widget thoải mái như trong layout Default.

---

## II. Tạo Dashboard tự động

Điều kiện tiên quyết cần phải có trước khi thiết kế Dashboard:
 - Trong hệ thống có device profile mang tên "Assignment - IoT project - DeviceProfile" được thiết lập như trong folder DeviceProfile.  
 - Trong hệ thống có widget mang tên "IoT Assignment RPC Controller" được thiết lập như trong folder RPC_widget.  
 - Các thiết bị sử dụng device profile "Assignment - IoT project - DeviceProfile" muốn hiển thị trên dashboard phải được public.  

Sau khi người dùng đã thỏa hết các điều kiện trên, người dùng có thể thực hiện các bước: Dashboards → Add dashboard → Import Dashboard → Kéo thả file iot_assignment_-_dashboard.json vào → Import. Sau khi thực hiện, người dùng sẽ có 1 dashboard như thiết lập thủ công ở trên. Tuy nhiên, việc học hướng dẫn của phần Tạo Dashboard thủ công sẽ giúp người dùng hiểu bản chất và cách thức hoạt động của dashboard.

---

### III. Link tới Dashboard hoàn chỉnh

Phần Dashboard hoàn chỉnh sẽ được demo trong link: https://app.coreiot.io/dashboard/d525ecb0-e5c0-11f1-9e5a-0bef1c51c7aa?publicId=09953ee0-f446-11f1-bf78-4164591af315

---