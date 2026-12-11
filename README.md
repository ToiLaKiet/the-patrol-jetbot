<div align="center">

<img src="public/jetbot.png" alt="Patrol JetBot — robot học tuyến đường, tạo bản đồ topo và lặp lại để tuần tra trong nhà" width="100%">

# 🤖 The Patrol JetBot

**Học một tuyến đường. Ghi nhớ bằng hình ảnh. Lặp lại để tuần tra.**

<p>
  <img src="https://img.shields.io/badge/Platform-Jetson_Nano-76B900?style=flat-square" alt="Nền tảng Jetson Nano">
  <img src="https://img.shields.io/badge/Navigation-Teach_%26_Repeat-2563EB?style=flat-square" alt="Điều hướng Teach & Repeat">
  <img src="https://img.shields.io/badge/Models-CosPlace_%2B_GNM-7C3AED?style=flat-square" alt="Mô hình CosPlace và GNM">
  <img src="https://img.shields.io/badge/Status-Đang_phát_triển-F59E0B?style=flat-square" alt="Trạng thái: đang phát triển">
</p>

[Tổng quan](#tong-quan) · [Luồng hoạt động](#luong-hoat-dong) · [Cài đặt](#cai-dat) · [Chạy robot](#chay-robot) · [Tài liệu](#tai-lieu)

</div>

---

<a id="tong-quan"></a>

## 🔎 Tổng quan

Đồ án xây dựng robot JetBot có thể học một tuyến đường trong nhà rồi tự
lặp lại tuyến đó để tuần tra. Người dùng lái robot một lần bằng joystick;
camera ghi lại các quan sát để tạo bản đồ topo gồm các điểm trên tuyến.
Khi chạy lại, robot so sánh ảnh hiện tại với bản đồ, chọn mục tiêu phía
trước và dự đoán waypoint để điều khiển hai bánh.

| Giai đoạn | Robot làm gì? | Kết quả |
| --- | --- | --- |
| 🎮 **Teach** | Người dùng lái bằng joystick, camera ghi các quan sát | Ảnh JPEG + `samples.csv` |
| 🗺️ **Topomap** | Lấy mẫu ảnh theo timestamp của phiên Teach | Các ảnh node trên tuyến |
| 🧭 **Repeat** | Định vị bằng CosPlace + Bayesian, chọn subgoal và dự đoán waypoint bằng GNM | Lệnh vận tốc qua safety tới hai bánh |

<a id="luong-hoat-dong"></a>

## 🔁 Luồng hoạt động

```mermaid
flowchart LR
    subgraph Teach["TEACH · Học tuyến đường"]
        direction LR
        Joystick["Joystick → Safety → Motor<br/>khoảng 50 Hz"]
        Recorder["Camera + lệnh motor<br/>Recorder · khoảng 5 Hz"]
        Data["JPEG + samples.csv"]
        Topomap["Topomap<br/>lấy mẫu 2 giây, giữ ảnh đầu/cuối"]
        Joystick --> Recorder --> Data --> Topomap
    end
    subgraph Repeat["REPEAT · Lặp lại tuyến đường"]
        direction LR
        Camera["Camera / ảnh query"]
        Localization["CosPlace + Bayesian<br/>node và posterior"]
        GNM["Subgoal → GNM<br/>waypoints"]
        Motor["PD controller → Safety<br/>Motor · chế độ --live"]
        Camera --> Localization
        Localization -->|"--navigate / --live"| GNM
        GNM --> Motor
    end
    Topomap --> Localization
    style Teach fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    style Repeat fill:#f0fdf4,stroke:#16a34a,color:#14532d
```

### Các bước chính theo PlaceNav

- **Teach:** lái bằng joystick và ghi JPEG + CSV khoảng 5 Hz → kết thúc phiên →
  chạy `create_topomap.py` để xuất ảnh node theo timestamp, mặc định lấy mẫu
  cách nhau ít nhất 2 giây và luôn giữ ảnh đầu/cuối; đoạn cuối có thể ngắn hơn.
  ROSBag chưa triển khai; luồng tạo map hiện không cần ROS/odometry.
- **Navigation:** ảnh camera + TOPOMAP → inference/định vị → chọn subgoal →
  GNM predict waypoints → PD controller đổi sang `(v, omega)` → safety →
  `JetMotors.drive()`. Đã nối CosPlace + Bayesian → subgoal → GNM → `(v, w)`
  trên chuỗi ảnh qua CLI `--navigate`; `--live` nối camera trực tiếp, safety và motor.

<a id="cai-dat"></a>

## 🛠️ Cài đặt trên JetBot

### Cấu hình sử dụng

| Thành phần | Phiên bản |
| --- | --- |
| Phần cứng | NVIDIA Jetson Nano · ARM64 |
| Hệ điều hành | JetPack 4.5 · L4T 32.5.0 · Ubuntu 18.04 |
| Python | 3.6.9 |
| CUDA / TensorRT | 10.2 / 7.1.3 |
| PyTorch / torchvision | 1.10.0 / 0.11.1 |
| NumPy / JetBot | 1.19.5 / 0.4.3 |
| Human Detector | YOLOv5s v6.1 · TensorRT FP16 |

Hướng dẫn dành cho JetBot đã có JetPack 4.5 và chưa tạo `.venv`. Chạy lần lượt các khối lệnh trong cùng phiên Bash; dừng nếu có lỗi. Các bước đã được điều chỉnh theo lỗi cài đặt thực tế nhưng chưa được kiểm thử lại từ đầu trên một JetBot sạch.

> [!IMPORTANT]
> Dùng Python hệ thống và OpenCV/TensorRT từ JetPack; không cài `opencv-python` hoặc `opencv-python-headless` từ PyPI, không nâng cấp CUDA/TensorRT riêng. Nếu đã có `.venv` đang hoạt động, không tạo lại hoặc xóa môi trường đó.

### 1 · Cài thư viện hệ thống

```bash
sudo apt update
sudo apt install git curl ca-certificates cmake build-essential pkg-config python3-dev \
  libgirepository1.0-dev libcairo2-dev libglib2.0-dev libffi-dev \
  libfreetype6-dev libpng-dev libjpeg-dev zlib1g-dev \
  libopenblas-dev liblapack-dev gfortran libopenmpi-dev \
  libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev libportmidi-dev \
  gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  python3-libnvinfer protobuf-compiler libprotobuf-dev
```

Nếu JetPack chưa có OpenCV Python, cài binding từ kho APT NVIDIA tương ứng với JetPack 4.5 (không chấp nhận gỡ/hạ cấp các gói JetPack đang dùng):

```bash
sudo apt install libopencv-python
```

### 2 · Cài uv và clone repo

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

cd ~
git clone --branch refactor/for-comprehensive-reading \
  https://github.com/ToiLaKiet/the-patrol-jetbot.git
cd ~/the-patrol-jetbot/robot
```

Nếu đã có repo, chỉ cần vào thư mục `robot/` của branch tương ứng. Các lệnh bên dưới đều chạy từ thư mục này.

### 3 · Tạo `.venv` và cài build tools

```bash
export OPENBLAS_CORETYPE=ARMV8
export MAX_JOBS=1
export CMAKE_BUILD_PARALLEL_LEVEL=1

uv venv --python /usr/bin/python3 --system-site-packages --no-python-downloads

uv pip install --python .venv/bin/python \
  --no-cache --link-mode copy --only-binary=:all: \
  'setuptools==59.6.0' 'wheel==0.37.1' 'six==1.17.0' 'numpy==1.19.5'

uv pip install --python .venv/bin/python --no-build-isolation --link-mode copy \
  'pycairo==1.20.1' 'spidev==3.6'

grep -qxF 'export OPENBLAS_CORETYPE=ARMV8' ~/.bashrc || \
  echo 'export OPENBLAS_CORETYPE=ARMV8' >> ~/.bashrc
```

### 4 · Cài runtime dependencies

```bash
uv add 'spidev==3.6; python_version < "3.7"' --frozen
uv lock --no-build-isolation
uv sync --locked --inexact --no-build-isolation --link-mode copy
```

Pin `spidev` và cập nhật `uv.lock` một lần vì lockfile gốc chưa đầy đủ. Nếu repo đã commit pin và lockfile mới, chỉ cần chạy lệnh sync. Lưu các thay đổi của [pyproject.toml](robot/pyproject.toml) và [uv.lock](robot/uv.lock) vào repo sau khi setup thành công.

### 5 · Cài PyTorch và torchvision

<details>
<summary><strong>📦 PyTorch 1.10.0 / torchvision 0.11.1 (CUDA 10.2)</strong></summary>

```bash
curl -fL --retry 3 https://nvidia.box.com/shared/static/fjtbno0vpo676a25cgvuqc1wty0fkkg6.whl \
  -o /tmp/torch-1.10.0-cp36-cp36m-linux_aarch64.whl &&
uv pip install --python .venv/bin/python --link-mode copy \
  /tmp/torch-1.10.0-cp36-cp36m-linux_aarch64.whl

MAX_JOBS=1 BUILD_VERSION=0.11.1 FORCE_CUDA=1 TORCH_CUDA_ARCH_LIST=5.3 \
  uv pip install -v --python .venv/bin/python --no-deps --no-build-isolation \
  --link-mode copy 'git+https://github.com/pytorch/vision.git@v0.11.1'
```

Wheel từ [NVIDIA](https://forums.developer.nvidia.com/t/pytorch-for-jetson/72048/1276). Torchvision được build từ source, có thể mất nhiều thời gian trên Nano 4GB.

</details>

### 6 · Cài toàn bộ dependencies để build YOLOv5

```bash
uv pip install --python .venv/bin/python --no-build-isolation --link-mode copy \
  'numpy==1.19.5' 'pandas==1.1.5' 'requests==2.27.1' 'protobuf==3.19.6'

OPENBLAS_CORETYPE=ARMV8 MAX_JOBS=1 CMAKE_BUILD_PARALLEL_LEVEL=1 \
  uv sync -v --locked --inexact --no-build-isolation --link-mode copy --group build
```

Group `build` gồm Matplotlib, Pandas, Requests, SciPy, tqdm, Seaborn, ONNX, Protobuf và Psutil. Không cài `requirements.txt` của YOLOv5 upstream để tránh thay đổi Torch và OpenCV.

### 7 · Tải trọng số mô hình

```bash
mkdir -p checkpoints .cache

curl -fL --retry 3 \
  https://github.com/ultralytics/yolov5/releases/download/v6.1/yolov5s.pt \
  -o checkpoints/yolov5s.pt
```

| Mô hình | Link tải gốc | Đường dẫn từ thư mục repo |
| --- | --- | --- |
| GNM Large | [Checkpoint](https://drive.google.com/file/d/1WluphDqeTY5eTGp98Nkc3St6fr9PyrA5/view?usp=drive_link) | `robot/checkpoints/gnm_large.pth` |
| CosPlace độ phân giải thấp | [Checkpoint](https://drive.google.com/file/d/1M1rvlRYiV9F0VHKggAOyzun4PwGFTlZ1/view?usp=sharing) | `robot/checkpoints/efficientnet_85x85.pth` |
| YOLOv5s v6.1 | [Checkpoint](https://github.com/ultralytics/yolov5/releases/download/v6.1/yolov5s.pt) | `robot/checkpoints/yolov5s.pt` |

Với hai checkpoint Google Drive (GNM Large và CosPlace), mở link trong bảng bằng trình duyệt, bấm **Tải xuống (Download)** và xác nhận tải nếu Google Drive yêu cầu. Đổi tên hai file lần lượt thành `gnm_large.pth` và `efficientnet_85x85.pth`, rồi đặt vào thư mục `robot/checkpoints/` trên JetBot (tức `checkpoints/` nếu đang đứng trong `robot/`).

Không dùng `curl` để tải hai link Google Drive: trang xác nhận tải có thể bị lưu thành file `.pth`, gây lỗi `invalid load key, '<'` khi nạp model. Lệnh `curl` ở trên chỉ dùng để tải YOLOv5s từ GitHub. Chỉ load checkpoint từ nguồn tin cậy.

### 8 · Build TensorRT Engine

```bash
if [ ! -d .cache/yolov5 ]; then
  git clone --branch v6.1 --depth 1 https://github.com/ultralytics/yolov5.git .cache/yolov5
fi

sudo apt install fonts-dejavu-core
mkdir -p "${YOLOV5_CONFIG_DIR:-$HOME/.config/Ultralytics}"
if [ ! -s "${YOLOV5_CONFIG_DIR:-$HOME/.config/Ultralytics}/Arial.ttf" ]; then
  cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf \
    "${YOLOV5_CONFIG_DIR:-$HOME/.config/Ultralytics}/Arial.ttf"
fi

OPENBLAS_CORETYPE=ARMV8 uv run --no-sync python src/humandetector/build_engine.py
```

Dùng DejaVu Sans dưới tên `Arial.ttf` trong cache để YOLOv5 v6.1 không tự tải font và gặp lỗi `HTTP Error 308: Permanent Redirect` trên Python 3.6. Font chỉ phục vụ vẽ nhãn, không thay đổi trọng số mô hình; bước trên giữ lại font đã có nếu file không rỗng.

Dùng source [YOLOv5 v6.1](https://github.com/ultralytics/yolov5/tree/v6.1) (nếu đã có cache, cần đúng tag này). Script export ONNX opset 12 trên CPU bằng tiến trình riêng, chỉ giữ một output COCO. Sau khi tiến trình export kết thúc, script gọi `trtexec` để build TensorRT FP16 trên JetBot. Cách này tránh giữ mô hình PyTorch trong RAM lúc build engine. Mặc định input 320×320, batch 1, workspace 256 MiB (`--workspace 0.25`, đơn vị GiB); workspace không phải giới hạn tổng RAM.

Script tìm `trtexec` tại `/usr/src/tensorrt/bin/trtexec` hoặc trong `PATH`; nếu đặt ở nơi khác, dùng `--trtexec /đường/dẫn/trtexec`. ONNX được lưu vào `checkpoints/yolov5s.onnx` trước khi build. Engine chỉ được lưu vào `checkpoints/yolov5s.engine` sau khi kiểm tra binding tương thích với `HumanDetector`; build thất bại giữ lại engine cũ nếu có. Log TensorRT được ghi vào `checkpoints/yolov5s.build.log`, có thể theo dõi từ terminal khác bằng:

```bash
tail -f checkpoints/yolov5s.build.log
```

Chỉ cần build một lần trên GPU và phiên bản TensorRT đích; có thể đổi kích thước với `--imgsz`. Luồng build này cần được kiểm thử trên Nano. Nếu Jetson reboot khi build, kiểm tra nguồn cấp và log hệ thống; giảm bộ nhớ lúc build không bảo đảm xử lý được nguyên nhân reboot.

Kiểm tra luồng gọi tiến trình, xử lý build lỗi và binding bằng mock trên CPU: `uv run --no-sync python scripts/check_build_engine.py`. Bài kiểm tra này không export checkpoint thật hoặc build engine trên GPU.

Trong `--live`, Human Detector chạy bằng worker riêng, gửi timestamp, bounding box và confidence qua queue; navigation không chờ kết quả. Khi thấy người, vòng chính in `HUMAN: ...`. Pipeline chưa được kiểm thử hoàn chỉnh trên Nano.

> [!WARNING]
> Human Detector hiện chỉ phát hiện và ghi log, **không dừng motor hoặc tránh va chạm**.

---

<a id="chay-robot"></a>

## 🚀 Chạy trên JetBot

Mỗi lần mở terminal mới, vào `robot/`. `uv run --no-sync` dùng `.venv` đã
chuẩn bị, không cần activate hoặc đồng bộ lại trước mỗi lần chạy:

```bash
cd ~/the-patrol-jetbot/robot
export OPENBLAS_CORETYPE=ARMV8
```

Nếu clone ở vị trí khác, thay đường dẫn trên bằng đường dẫn repo thực tế.

### 1 · Teach — lái và ghi tuyến đường

```sh
# Joystick + ghi JPEG/CSV; mặc định lưu vào teach/
uv run --no-sync python src/teach/record_route.py
```

Teach mặc định mở camera và ghi dữ liệu. Đưa cần về giữa, thả L1 rồi giữ L1
để lái; thả L1 để dừng, `Ctrl+C` để kết thúc và đóng tài nguyên.
L1 mặc định là button 4. Với chế độ tay cầm đang báo L1 là button 6, dùng:

```sh
uv run --no-sync python src/teach/record_route.py --l1-button 6
```

### 2 · Topomap — tạo bản đồ từ phiên Teach

```sh
# Thay run_... bằng thư mục phiên đã in ra sau khi kết thúc Teach
uv run --no-sync python src/teach/create_topomap.py teach/run_... topomaps/route_a
```

Tạo topomap là bước riêng sau khi đóng phiên; thư mục map đích phải chưa tồn tại.
Chi tiết lấy mẫu và giới hạn ở [hướng dẫn Teach](robot/src/teach/README.md).

### 3 · Định vị thử — kiểm tra trên ảnh

```sh
# Chưa điều khiển motor; thay run_... bằng phiên thực tế
uv run --no-sync python src/navigation/main.py \
  --topomap-dir topomaps/route_a --query teach/run_.../images
```

### 4 · Repeat — điều hướng trực tiếp từ camera

> [!WARNING]
> `--live` **có thể làm bánh quay** sau khi đủ 6 ảnh và posterior đạt ngưỡng.
> Kê bánh để kiểm tra chiều quay trước khi thử dưới đất; `Ctrl+C` để dừng motor.
> Chưa có tránh vật cản, tiếp quản joystick hoặc watchdog phần cứng.

Chạy Repeat điều khiển motor từ camera, sau khi đo hiệu chỉnh trên JetBot.
Thay ba giá trị trong dấu `<...>` bằng số thực của robot/tuyến; không gõ nguyên dấu ngoặc:

```sh
uv run --no-sync python src/navigation/main.py \
  --live --topomap-dir topomaps/route_a \
  --max-v 0.10 --max-w 0.60 --max-duty 0.10 \
  --wheelbase <khoang_cach_hai_banh_m> --v-full <van_toc_banh_o_duty_1_m_s> \
  --min-posterior <nguong_da_kiem_tra_tren_tuyen>
```

<details>
<summary><strong>🧪 Ví dụ tham số chạy — cần hiệu chỉnh theo robot và tuyến thực tế</strong></summary>

```sh
uv run --no-sync python src/navigation/main.py \
  --live --topomap-dir topomaps/route_h \
  --max-v 0.05 --max-w 0.40 --max-duty 0.10 \
  --wheelbase 0.10 --v-full 0.50 \
  --min-posterior 0.10 --startup-timeout 90 \
  --command-timeout 5
```

</details>

**Hành vi khởi động và dừng phiên**

- **Khởi động:** model warm-up trước khi mở camera. `--startup-timeout` mặc định
  30 giây cho warm-up và thêm 30 giây chờ frame/waypoint đầu sau khi camera mở xong;
  motor còn dừng trong giai đoạn này.
- **Độ mới dữ liệu:** `--command-timeout` mặc định 1 giây để chặn ảnh/waypoint quá hạn.
  Waypoint khởi động quá hạn hoặc posterior dưới ngưỡng được bỏ qua khi motor còn dừng;
  chờ kết quả hợp lệ trong cùng ngân sách startup, không tăng giới hạn tuổi waypoint.
- **Dừng phiên:** sau lệnh hợp lệ đầu, waypoint quá hạn hoặc posterior dưới ngưỡng
  làm dừng phiên. Camera ngừng cập nhật hoặc model lỗi cũng kết thúc phiên.

Chi tiết tại [hướng dẫn Repeat](robot/src/navigation/README.md#repeat-trực-tiếp--motor).

<a id="tai-lieu"></a>

## 📚 Mã nguồn

| Tài liệu | Nội dung |
| --- | --- |
| [🎮 Teach](robot/src/teach/README.md) | Thu dữ liệu bằng joystick, tạo topomap và giới hạn lấy mẫu |
| [🧭 Navigation](robot/src/navigation/README.md) | CosPlace + Bayesian, GNM → `(v, w)` và Repeat qua `--live` |
| [🛡️ Safety](robot/src/safety/README.md) | Kiểm tra dữ liệu và giới hạn lệnh điều khiển |
| [⚙️ Hardware](robot/src/hardware/README.md) | Camera, motor và giao tiếp JetBot |
| [🕹️ Teleop](robot/src/teleop/README.md) | Điều khiển bằng joystick |

Điểm bắt đầu: [Teach recorder](robot/src/teach/record_route.py) · [Navigation CLI](robot/src/navigation/main.py).
