# Patrol · JetBot

Chạy từ thư mục gốc của repo. Demo cần Python 3.6+ với NumPy và OpenCV.

```sh
python3 app/backend/main.py --demo
python3 app/backend/test_viewer.py
```

Mở http://127.0.0.1:8000/ . Demo dùng hình và số liệu giả lập. Khung người biến mất 2 giây mỗi chu kỳ 12 giây. Dừng bằng Ctrl+C.

## Chọn chế độ

1. **Teach** mở record_route.py bằng Python của app. Trên robot, kết nối tay cầm, đưa cần về giữa, thả L1 rồi xác nhận. Giữ L1 để lái. Thả L1 trước khi bấm **Kết thúc Teach**. Nút này gửi SIGINT như Ctrl+C. Đóng tab không kết thúc Teach. Có thể dùng --l1-button 6 nếu mapping của tay cầm yêu cầu.
2. **Topomap** chọn phiên trong robot/teach rồi xuất ảnh cách nhau ít nhất 2 giây (luôn giữ ảnh cuối) vào robot/topomaps cùng tên phiên. Không ghi đè tuyến cũ.
3. **Định vị live** chọn tuyến mới hoặc tuyến đã có. Dashboard hiện khi có kết quả đầu tiên. Bấm **Dừng định vị** để quay lại. Trong lúc nạp model, lệnh dừng có thể phải chờ nạp xong.

Trong demo mọi thao tác chỉ mô phỏng trong bộ nhớ.

## Camera thật

Dùng môi trường Python của robot với JetPack, TensorRT, PyTorch CUDA và các checkpoint hiện có. Đặt MAX_V, MAX_W theo cấu hình navigation đã hiệu chỉnh.

```sh
robot/.venv/bin/python app/backend/main.py --max-v "$MAX_V" --max-w "$MAX_W" --frame-rate 5
```

Để xem từ laptop, chạy `ssh -N -L 8000:127.0.0.1:8000 user@jetbot` trên laptop với tài khoản và tên máy thực tế rồi mở cùng URL. Server chỉ nghe trên loopback.

Có thể thêm --topomap-dir robot/topomaps/route_a để chọn trước tuyến. Khi định vị, app tự mở camera và nạp model. Không chạy đồng thời với phiên navigation đang dùng camera. Chỉ Teach khởi tạo motor. Vận tốc hiển thị là dự đoán của controller.

YOLO và GNM xử lý tuần tự. Sau khi đủ ảnh context, mỗi sự kiện SSE gửi một JPEG và kết quả tương ứng. FPS phụ thuộc tốc độ inference. Khi đến node cuối, app đóng camera và giữ ảnh cuối tới khi bấm Về menu.

Detector trả một khung người có điểm cao nhất. Đồ thị nhìn từ trên xuống tự chỉnh tỷ lệ, đánh dấu waypoint thứ ba. Khoảng cách ước tính dùng max_v / frame_rate như controller.

## Quỹ đạo trên ảnh camera

Bật **Quỹ đạo ước lượng** để xem đường nối các điểm GNM trên cùng ảnh inference. Điểm 3 màu cam là mục tiêu controller. Mở **Góc chiếu camera** để chỉnh chiều cao từ mặt đất đến tâm ống kính, góc chúc xuống so với đường ngang và góc nhìn ngang của ảnh sau khi cắt. Thay đổi chỉ áp dụng trên trình duyệt, mất khi tải lại.

Mặc định cho ảnh thật là 9 cm, 12° và 86° (giả định). Demo dùng 4,5 cm, 3° và 86°. Phép chiếu giả định nền phẳng, camera thẳng trục robot, tâm ảnh ở giữa, chưa bù méo ống kính hay độ lệch vị trí lắp. Điểm ngoài ảnh không được kéo vào khung. Lớp vẽ không thay đổi lệnh điều khiển.
