# Hướng dẫn tạo device profile
## I. Tạo device profile thủ công

Điều kiện tiên quyết cần phải có trước khi tạo Device Profile:
 - Trong hệ thống có rule chain mang tên "Assignment - IoT project - RuleChain" được thiết lập như trong folder Rulechain.  

Người dùng thực hiện các bước: Profiles → Device profiles → Add device profile → Create new device profile → Đặt tên "Assignment - IoT project - DeviceProfile" và chọn rule chain "Assignment - IoT project - RuleChain" → Next: Transport configuration → Transport type chọn MQTT → Add. Người dùng có thể tham khảo cấu hình đi kèm trong folder này để có thể thiết kế device profile phù hợp.

---

## II. Tạo device profile tự động

Điều kiện tiên quyết cần phải có trước khi tạo Device Profile:
 - Trong hệ thống có rule chain mang tên "Assignment - IoT project - RuleChain" được thiết lập như trong folder Rulechain.  

Sau khi người dùng đã thỏa hết các điều kiện trên, người dùng có thể thực hiện các bước: Profiles → Device profiles → Add device profile → Import device profile → Kéo thả file assignment_-_iot_project_-_deviceprofile.json vào → Import. Sau khi thực hiện, người dùng sẽ có 1 device profile như thiết lập thủ công ở trên. Tuy nhiên, việc đọc hướng dẫn của phần Tạo device profile thủ công sẽ giúp người dùng hiểu bản chất và cách thức hoạt động của device profile.

---