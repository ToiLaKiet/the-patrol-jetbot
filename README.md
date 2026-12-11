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

| Thành phần | Phiên bản / yêu cầu |
| --- | --- |
| Phần cứng | **NVIDIA Jetson Nano · ARM64 (`aarch64`)** |
| Hệ điều hành | JetPack **4.5** / L4T **32.5.0** |
| Python | **3.6.9** |
| CUDA | **10.2**, từ JetPack |
| TensorRT | **7.1.3**, từ JetPack |
| Camera runtime | OpenCV từ JetPack, **có GStreamer** |
| Mô hình | PyTorch **1.10.0** / torchvision **0.11.1**, CUDA build **10.2** |
| JetBot | **0.4.3** |
| NumPy | **1.19.5** |
| Quản lý môi trường | `uv` + `.venv` |

Dependency Python được khai báo trong [pyproject.toml](robot/pyproject.toml).
PyTorch/torchvision cài riêng; OpenCV và TensorRT dùng bản hệ thống của JetPack.
Human detector dùng **YOLOv5s v6.1**, chạy engine bằng TensorRT trực tiếp, không cần package `ultralytics`.

Thực hiện trong terminal trên JetBot hoặc qua SSH; dùng cùng host/container cho các bước dưới.

### 1 · Cài thư viện hệ thống

Cài các gói native để build JetBot, Pygame và PyGObject:

```sh
sudo apt update
sudo apt install git curl ca-certificates cmake build-essential pkg-config python3-dev \
  libgirepository1.0-dev libcairo2-dev libglib2.0-dev libffi-dev \
  libfreetype6-dev libpng-dev libjpeg-dev zlib1g-dev \
  libopenblas-dev liblapack-dev gfortran \
  libsdl2-dev libsdl2-image-dev libsdl2-mixer-dev libsdl2-ttf-dev libportmidi-dev \
  gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 \
  gstreamer1.0-tools gstreamer1.0-plugins-base gstreamer1.0-plugins-good \
  python3-libnvinfer
```

### 2 · Cài uv và tải repo

Nếu chưa có uv, dùng [installer chính thức](https://docs.astral.sh/uv/getting-started/installation/):

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
. "$HOME/.local/bin/env"
```

Nếu đã có repo, chỉ cần vào `~/the-patrol-jetbot/robot`, bỏ qua lệnh clone.

```sh
cd ~
git clone https://github.com/ToiLaKiet/the-patrol-jetbot.git
cd ~/the-patrol-jetbot/robot
```

### 3 · Tạo `.venv` và đồng bộ dependency

Repo đã có [pyproject.toml](robot/pyproject.toml) và [uv.lock](robot/uv.lock).
Chạy từ `robot/`; giữ môi trường đang có nếu nó hoạt động tốt:

```sh
export OPENBLAS_CORETYPE=ARMV8
if [ ! -d .venv ]; then
  uv venv --python /usr/bin/python3 --system-site-packages
fi
uv lock
uv sync --locked --inexact
```

> [!IMPORTANT]
> `--system-site-packages` cho Python trong `.venv` thấy OpenCV/TensorRT của JetPack.
> Với `.venv` đã có, đặt `include-system-site-packages = true` trong `.venv/pyvenv.cfg`.
> OpenCV phải có GStreamer; **không cài chồng `opencv-python`/headless từ PyPI** để thay bản JetPack.

`uv lock` cập nhật lockfile theo `pyproject.toml`; `--locked` yêu cầu sync đúng
lockfile đó. `--inexact` giữ các package cài riêng như
PyTorch/torchvision nếu không xung đột với dependency của dự án.

### 4 · Cài PyTorch/torchvision bằng uv

PyTorch/torchvision được cài riêng, chưa nằm trong `uv.lock`. Cặp đã chạy
trên Nano của dự án là **PyTorch 1.10.0 / torchvision 0.11.1**, CUDA build
**10.2**. Nếu đã có cặp này, bỏ qua bước cài dưới đây.

<details>
<summary><strong>📦 Cài PyTorch/torchvision nếu môi trường chưa có</strong></summary>

Cài wheel Python 3.6 / ARM64 từ [hướng dẫn NVIDIA cho JetPack 4](https://forums.developer.nvidia.com/t/pytorch-for-jetson/72048/1276),
chạy trong `robot/`:

```sh
curl -fL https://nvidia.box.com/shared/static/fjtbno0vpo676a25cgvuqc1wty0fkkg6.whl \
  -o /tmp/torch-1.10.0-cp36-cp36m-linux_aarch64.whl &&
uv pip install --python .venv/bin/python /tmp/torch-1.10.0-cp36-cp36m-linux_aarch64.whl
```

Với torchvision, build từ [tag v0.11.1](https://github.com/pytorch/vision/tree/v0.11.1)
sau khi cài Torch. Giữ dependency hiện tại bằng `--no-deps`:

```sh
uv pip install --python .venv/bin/python 'wheel==0.37.1' &&
MAX_JOBS=1 BUILD_VERSION=0.11.1 uv pip install --python .venv/bin/python --no-deps --no-build-isolation \
  'git+https://github.com/pytorch/vision.git@v0.11.1'
```

</details>

### Tải trọng số mô hình

Từ thư mục gốc repo, tạo thư mục lưu checkpoint trước:

```sh
mkdir -p robot/checkpoints
```

Trước khi chạy định vị hoặc Repeat, tải hai checkpoint `.pth` do PlaceNav cung cấp
và lưu theo đường dẫn mặc định của JetBot:

| Mô hình | Link tải | Đường dẫn lưu từ thư mục repo |
| --- | --- | --- |
| GNM Large | [Tải checkpoint](https://drive.google.com/file/d/1WluphDqeTY5eTGp98Nkc3St6fr9PyrA5/view?usp=drive_link) | `robot/checkpoints/gnm_large.pth` |
| CosPlace độ phân giải thấp | [Tải checkpoint](https://drive.google.com/file/d/1M1rvlRYiV9F0VHKggAOyzun4PwGFTlZ1/view?usp=sharing) | `robot/checkpoints/efficientnet_85x85.pth` |

Đổi tên file tải về cho khớp bảng trên và lưu vào `robot/checkpoints/`.
Khi chạy từ `robot/`, có thể chọn đường dẫn khác bằng `--checkpoint` (CosPlace)
và `--gnm-checkpoint` (GNM). Bản JetBot dùng `robot/checkpoints/`, khác với
`src/model_weights/` trong hướng dẫn PlaceNav gốc.

#### YOLOv5s v6.1 — checkpoint cho phát hiện người

Từ thư mục gốc repo, tải checkpoint COCO chính thức (bản YOLOv5 gốc):

```sh
curl --fail --location --retry 3 \
  --output robot/checkpoints/yolov5s.pt \
  https://github.com/ultralytics/yolov5/releases/download/v6.1/yolov5s.pt
```

Dùng source export cùng phiên bản v6.1. Bản này hỗ trợ Python 3.6.2+ và có
nhánh export cho TensorRT 7. Cài dependency build riêng bằng `uv`, giữ nguyên
PyTorch/torchvision CUDA và OpenCV của JetPack:

```sh
mkdir -p robot/.cache
git clone --branch v6.1 --depth 1 https://github.com/ultralytics/yolov5.git robot/.cache/yolov5
cd robot
uv lock
uv sync --locked --inexact --group build
uv run --no-sync python src/humandetector/build_engine.py
```

Script nhận `checkpoints/yolov5s.pt`, export ONNX rồi build TensorRT FP16,
input cố định 320×320, batch 1. Hai file được lưu cạnh checkpoint:
`checkpoints/yolov5s.onnx` và `checkpoints/yolov5s.engine`.
Có thể chọn checkpoint/source khác bằng đối số đường dẫn và `--yolov5-dir`;
chọn kích thước input bằng `--imgsz` (ví dụ `224`). Build có thể ghi đè file cũ.

Build trên JetBot hoặc máy cùng model GPU và phiên bản TensorRT. Chỉ cần build
một lần; `HumanDetector()` mặc định load `checkpoints/yolov5s.engine`, tự đọc
kích thước input, lọc lớp `person` và trả bounding box có confidence cao nhất
trong tọa độ ảnh camera gốc. Khi không có người, trả `(False, None, None)`.

Pipeline chưa được chạy thử trên Nano; cần đo thời gian khi chạy cùng CosPlace/GNM.
Trong `--live`, worker TensorRT đọc ảnh mới theo `--frame-rate`, gửi timestamp,
bounding box và confidence qua queue riêng. Khi thấy người, vòng chính chỉ in
`HUMAN: timestamp=... box=... confidence=...`, motor tiếp tục theo navigation.
Navigation không chờ kết quả detector. Kết quả quá hạn bị bỏ qua; detector lỗi
thì báo lỗi và dừng riêng worker detection, không kết thúc navigation.
Source và checkpoint upstream: [YOLOv5 v6.1](https://github.com/ultralytics/yolov5/tree/v6.1).

<a id="chay-robot"></a>

## 🚀 Chạy trên JetBot

Mỗi lần mở terminal mới, vào `robot/`. `uv run --no-sync` dùng `.venv` đã
chuẩn bị, không cần activate hoặc đồng bộ lại trước mỗi lần chạy:

```sh
cd ~/the-patrol-jetbot/robot
```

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
uv run --no-sync python src/placenav-navigation/main.py \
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
uv run --no-sync python src/placenav-navigation/main.py \
  --live --topomap-dir topomaps/route_a \
  --max-v 0.10 --max-w 0.60 --max-duty 0.10 \
  --wheelbase <khoang_cach_hai_banh_m> --v-full <van_toc_banh_o_duty_1_m_s> \
  --min-posterior <nguong_da_kiem_tra_tren_tuyen>
```

<details>
<summary><strong>🧪 Ví dụ tham số chạy — cần hiệu chỉnh theo robot và tuyến thực tế</strong></summary>

```sh
uv run --no-sync python src/placenav-navigation/main.py \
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

Chi tiết tại [hướng dẫn Repeat](robot/src/placenav-navigation/README.md#repeat-trực-tiếp--motor).

<a id="tai-lieu"></a>

## 📚 Mã nguồn

| Tài liệu | Nội dung |
| --- | --- |
| [🎮 Teach](robot/src/teach/README.md) | Thu dữ liệu bằng joystick, tạo topomap và giới hạn lấy mẫu |
| [🧭 Navigation](robot/src/placenav-navigation/README.md) | CosPlace + Bayesian, GNM → `(v, w)` và Repeat qua `--live` |
| [🛡️ Safety](robot/src/safety/README.md) | Kiểm tra dữ liệu và giới hạn lệnh điều khiển |
| [⚙️ Hardware](robot/src/hardware/README.md) | Camera, motor và giao tiếp JetBot |
| [🕹️ Teleop](robot/src/teleop/README.md) | Điều khiển bằng joystick |

Điểm bắt đầu: [Teach recorder](robot/src/teach/record_route.py) · [Navigation CLI](robot/src/placenav-navigation/main.py).
