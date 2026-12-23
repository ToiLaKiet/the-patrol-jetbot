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
3. **Định vị live** chọn tuyến mới hoặc tuyến đã có. Dashboard hiện khi có kết quả đầu tiên. Bấm **Dừng định vị** để quay lại. Trong lúc nạp model, lệnh dừng có thể phải chờ nạp xong.

Trong demo mọi thao tác chỉ mô phỏng trong bộ nhớ.

## Camera thật

Dùng môi trường Python của robot với JetPack, TensorRT, PyTorch CUDA và các checkpoint hiện có. Đặt MAX_V, MAX_W theo cấu hình navigation đã hiệu chỉnh.

```sh
robot/.venv/bin/python app/backend/main.py --max-v "$MAX_V" --max-w "$MAX_W" --frame-rate 5
```

Để xem từ laptop, chạy `ssh -N -L 8000:127.0.0.1:8000 user@jetbot` trên laptop với tài khoản và tên máy thực tế rồi mở cùng URL. Server chỉ nghe trên loopback.

### Xem log trên dashboard

Chạy từ thư mục gốc repo trên JetBot rồi mở **Log JetBot** trong giao diện. Ví dụ dưới dùng nút L1 số `6` và tunnel có cổng đích `8001`.

```sh
app_log=$(mktemp /tmp/patrol-jetbot.XXXXXX)
PYTHONUNBUFFERED=1 robot/.venv/bin/python app/backend/main.py \
  --max-v "$MAX_V" --max-w "$MAX_W" --port 8001 --l1-button 6 \
  --log-file "$app_log" 2>&1 | tee "$app_log"
```

Khung log hiển thị đầu ra gần nhất của app, bao gồm Teach và GStreamer. Bạn vẫn có thể xem cùng nội dung trong terminal chạy app. Tùy chọn này dành cho dashboard JetBot qua SSH.

Có thể thêm --topomap-dir robot/topomaps/route_a để chọn trước tuyến. Khi định vị, app tự mở camera và nạp model. Không chạy đồng thời với phiên navigation đang dùng camera. Chỉ Teach khởi tạo motor. Vận tốc hiển thị là dự đoán của controller.

YOLO và GNM xử lý tuần tự. Sau khi đủ ảnh context, mỗi sự kiện SSE gửi một JPEG và kết quả tương ứng. FPS phụ thuộc tốc độ inference. Khi đến node cuối, app đóng camera và giữ ảnh cuối tới khi bấm Về menu.

Detector trả một khung người có điểm cao nhất. Đồ thị nhìn từ trên xuống tự chỉnh tỷ lệ, đánh dấu waypoint thứ ba. Khoảng cách ước tính dùng max_v / frame_rate như controller.

## Quỹ đạo trên ảnh camera

Bật **Quỹ đạo ước lượng** để xem đường nối các điểm GNM trên cùng ảnh inference. Điểm 3 màu cam là mục tiêu controller. Mở **Góc chiếu camera** để chỉnh chiều cao từ mặt đất đến tâm ống kính, góc chúc xuống so với đường ngang và góc nhìn ngang của ảnh sau khi cắt. Thay đổi chỉ áp dụng trên trình duyệt, mất khi tải lại.

Mặc định cho ảnh thật là 9 cm, 12° và 86° (giả định). Demo dùng 4,5 cm, 3° và 86°. Phép chiếu giả định nền phẳng, camera thẳng trục robot, tâm ảnh ở giữa, chưa bù méo ống kính hay độ lệch vị trí lắp. Điểm ngoài ảnh không được kéo vào khung. Lớp vẽ không thay đổi lệnh điều khiển.
