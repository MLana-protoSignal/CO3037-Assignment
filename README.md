# Hướng dẫn sử dụng model
## 1. Tiền xử lý:
* Chạy lệnh system_preprocessing(path=...); để thực hiện tiền xử lý, path mặc định là cropdata_updated.csv ở trong cùng folder, người dùng có thể tự nhập hoặc chỉ cần xóa file cropdata_updated.csv cũ và thay bằng cropdata_updated.csv mới.
## 2. Huấn luyện mô hình:
* Chạy lệnh lightGBM_declare(...); để thực hiện khai báo mô hình, hàm này sẽ trả về mô hình đã khai báo
* Sau đó chạy lệnh lightGBM_train(model=..., path=...); để thực hiện huấn luyện mô hình cùng với dữ liệu đã được tiền xử lý. Path mặc định là cropdata_updated_preprocessed.csv ở trong cùng folder sau khi đã tiền xử lý.
## 3. Dự đoán:
* Chạy lệnh lightGBM_predict(...); để thực hiện dự đoán với các tham số đầu vào, hàm này sẽ trả về kết quả dưới dạng xác suất của label 0 và label 1. probability[0] dành cho xác suất của label 0 và probability[1] dành cho xác suất của label 1.
## 4. Tham số tối ưu:
Chờ cập nhật
