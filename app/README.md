# Patrol · JetBot

Chạy từ thư mục gốc của repo. Demo cần Python 3.6+ với NumPy và OpenCV.

```sh
robot/.venv/bin/python app/backend/main.py --demo
```

Mở http://127.0.0.1:8000/ . Demo dùng hình và số liệu giả lập. Khung người biến mất 2 giây mỗi chu kỳ 12 giây. Dừng bằng Ctrl+C.

Nếu app chạy trên JetBot, giữ app mở và chạy `ssh -N -L 8001:127.0.0.1:8000 jetbot@nano-4gb-jp45` từ laptop. Thay tên máy bằng IP của JetBot nếu cần, rồi mở http://127.0.0.1:8001/ trên laptop.

## Kiểm thử trên JetBot

Sau khi [cài môi trường robot](../README.md#cai-dat), chạy từ thư mục gốc repo.

```sh
robot/.venv/bin/python app/backend/test_viewer.py
ssh -N -L 8001:127.0.0.1:8000 jetbot@[IP_ADDRESS]
```

Test giả lập camera và model nhưng vẫn import module điều hướng. Module này dùng `dataclasses`, có sẵn từ Python 3.7. Trên JetPack 4.5, môi trường `robot/.venv` lấy bản backport `dataclasses==0.8` từ cấu hình của robot. Nếu môi trường này đã có nhưng vẫn báo thiếu `dataclasses`, cài backport vào đúng môi trường rồi chạy lại test.

```sh
uv pip install --python robot/.venv/bin/python 'dataclasses==0.8'
```

## Host demo trên Render

Đưa các thay đổi trong `app/` lên GitHub rồi tạo **Web Service** trên Render. Chọn repo và branch chứa `app/`, rồi điền các trường sau.

| Trường | Giá trị |
| --- | --- |
| Language | `Python 3` |
| Root Directory | `app` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `python backend/main.py --demo --port "$PORT" --demo-origin "$RENDER_EXTERNAL_URL"` |
| Instance Type | `Free` |

Sau khi deploy, mở link `onrender.com` do Render cấp và chọn **Định vị live** với `route_demo`. Web Service phục vụ cả giao diện và luồng dữ liệu mô phỏng, nên chỉ cần một link. Mọi người mở cùng link chia sẻ một phiên mô phỏng. Gói Free có thể mất một lúc để khởi động lại sau khi không có truy cập.

## Chọn chế độ

1. **Teach** mở record_route.py bằng Python của app. Trên robot, kết nối tay cầm, đưa cần về giữa, thả L1 rồi xác nhận. Giữ L1 để lái. Thả L1 trước khi bấm **Kết thúc Teach**. Nút này gửi SIGINT như Ctrl+C. Đóng tab không kết thúc Teach. Có thể dùng --l1-button 6 nếu mapping của tay cầm yêu cầu.
2. **Topomap** chọn phiên trong robot/teach rồi xuất ảnh cách nhau ít nhất 2 giây (luôn giữ ảnh cuối) vào robot/topomaps cùng tên phiên. Không ghi đè tuyến cũ.
3. **Tự hành** chọn tuyến mới hoặc tuyến đã có. **Chỉ xem định vị** mở camera và hiển thị dự đoán. **Thiết lập tự hành** mở phần hiệu chỉnh motor trên JetBot thật.

Trong demo mọi thao tác chỉ mô phỏng trong bộ nhớ. Chọn **Định vị live** để xem tuyến mô phỏng.

### Chạy tự hành trên JetBot

Chọn tuyến và mở **Thiết lập tự hành**. Khi tải trang, dashboard điền tốc độ tiến và tốc độ góc theo `--max-v` và `--max-w`, mặc định 0,1 m/s và 0,6 rad/s. Bạn có thể tăng hoặc giảm hai giá trị trên giao diện trước khi chạy. Giá trị nhập sẽ là giới hạn tốc độ cho phiên tự hành. Sau khi đổi cờ khởi động, tải lại trang để lấy giá trị mới.

Các ô còn lại dùng ví dụ `route_h` trong README gốc với khoảng cách hai bánh 0,10 m, tốc độ bánh ở duty 1 là 0,50 m/s, posterior tối thiểu 0,10 và duty tối đa 0,10. Kiểm tra [hiệu chỉnh theo robot và tuyến](../robot/src/navigation/README.md) trước khi chạy.

Dashboard và CLI dùng chung `run_motor_navigation()` trong `robot/src/navigation/main.py`. Dashboard mặc định dùng `--command-timeout 5 --startup-timeout 90` theo ví dụ `route_h`. CLI của robot mặc định dùng 1 và 30 giây. Tăng `--command-timeout` cũng kéo dài thời gian motor có thể chạy theo lệnh cũ. Log `LIVE` in hai giá trị khi bắt đầu tự hành.

Kê bánh lên khi thử lần đầu. Bấm **Chạy tự hành** và xác nhận. Sau khi nạp model, mở camera và có waypoint đủ tin cậy, robot có thể di chuyển trước khi trình duyệt hiển thị ảnh đầu tiên. Nút **Dừng motor** gửi yêu cầu dừng. Khi đến đích, robot dừng và giữ ảnh cuối.

Tab khởi chạy gửi tín hiệu mỗi 350 ms. Khi tab bị ẩn hoặc đóng, trình duyệt ngừng gửi. Server chờ tối đa 10 giây để nhận tín hiệu đầu tiên. Trong lúc nạp thư viện và model, motor chưa khởi tạo. Khi nạp xong, server gửi mã mới cho tab khởi chạy. Tab tự động phản hồi và phải hoàn tất trong 10 giây để cho phép khởi tạo motor. Cần cập nhật cả backend và frontend rồi tải lại trang.

Sau khi xác nhận, vòng điều khiển hủy phiên khi thiếu tín hiệu 1,5 giây. Cần khởi chạy lại để tiếp tục. Trong lúc nạp model, giao diện có thể chờ nạp xong mới về menu. Cơ chế dừng bằng phần mềm phụ thuộc vào tiến trình và driver còn hoạt động.

YOLO chạy song song và ghi log khi phát hiện người. Robot chưa tự tránh vật cản hoặc hỗ trợ tiếp quản bằng tay cầm khi tự hành.

## Camera thật

Dùng môi trường Python của robot với JetPack, TensorRT, PyTorch CUDA và các checkpoint hiện có. Có thể thêm `--max-v` và `--max-w` để đổi tốc độ điền sẵn.

```sh
robot/.venv/bin/python app/backend/main.py
```

Để xem từ laptop, chạy `ssh -N -L 8000:127.0.0.1:8000 user@jetbot` trên laptop với tài khoản và tên máy thực tế rồi mở cùng URL. Server chỉ nghe trên loopback.

### Xem log trên dashboard

Chạy từ thư mục gốc repo trên JetBot rồi mở **Log JetBot** trong giao diện. Ví dụ dưới dùng nút L1 số `6` và tunnel có cổng đích `8001`.

```sh
app_log=$(mktemp /tmp/patrol-jetbot.XXXXXX)
PYTHONUNBUFFERED=1 robot/.venv/bin/python app/backend/main.py \
  --port 8001 --l1-button 6 \
  --log-file "$app_log" 2>&1 | tee "$app_log"
```

Khung log hiển thị đầu ra gần nhất của app, bao gồm Teach và GStreamer. Bạn vẫn có thể xem cùng nội dung trong terminal chạy app. Tùy chọn này dành cho dashboard JetBot qua SSH.

Có thể thêm --topomap-dir robot/topomaps/route_a để chọn trước tuyến. Khi định vị, app tự mở camera và nạp model. Không chạy đồng thời với phiên navigation đang dùng camera. Teach và tự hành khởi tạo motor. Vận tốc hiển thị là dự đoán của controller.

Trong chế độ chỉ xem, YOLO và GNM xử lý tuần tự. Sau khi đủ ảnh context, mỗi sự kiện SSE gửi một JPEG và kết quả tương ứng. FPS phụ thuộc tốc độ inference. Khi đến node cuối, app đóng camera và giữ ảnh cuối tới khi bấm Về menu.

Detector trả một khung người có điểm cao nhất. Đồ thị nhìn từ trên xuống tự chỉnh tỷ lệ, đánh dấu waypoint thứ ba. Khoảng cách ước tính dùng max_v / frame_rate như controller.

## Quỹ đạo trên ảnh camera

Bật **Quỹ đạo ước lượng** để xem đường nối các điểm GNM trên cùng ảnh inference. Điểm 3 màu cam là mục tiêu controller. Mở **Góc chiếu camera** để chỉnh chiều cao từ mặt đất đến tâm ống kính, góc chúc xuống so với đường ngang và góc nhìn ngang của ảnh sau khi cắt. Thay đổi chỉ áp dụng trên trình duyệt, mất khi tải lại.

Mặc định cho ảnh thật là 9 cm, 12° và 86° (giả định). Demo dùng 4,5 cm, 3° và 86°. Phép chiếu giả định nền phẳng, camera thẳng trục robot, tâm ảnh ở giữa, chưa bù méo ống kính hay độ lệch vị trí lắp. Điểm ngoài ảnh không được kéo vào khung. Lớp vẽ không thay đổi lệnh điều khiển.
