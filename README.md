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
| Hệ điều hành | JetPack **4.5** / L4T **32.5.0** / Ubuntu **18.04** |
| Python | **3.6.9** (Python hệ thống) |
| CUDA | **10.2**, từ JetPack |
| TensorRT | **7.1.3**, từ JetPack |
| Camera runtime | OpenCV từ JetPack, **có GStreamer** |
| Mô hình | PyTorch **1.10.0** / torchvision **0.11.1**, CUDA build **10.2** |
| JetBot | **0.4.3** |
| NumPy | **1.19.5** |
| Build tools | setuptools **59.6.0**, wheel **0.37.1** |
| SPI | spidev **3.6** |
| Human detector | YOLOv5s **v6.1** / TensorRT FP16 |
| Quản lý môi trường | `uv` + `.venv` |

Dependency Python được khai báo trong [pyproject.toml](robot/pyproject.toml).
PyTorch/torchvision cài riêng; OpenCV và TensorRT dùng bản hệ thống của JetPack.
Human detector dùng **YOLOv5s v6.1**, chạy engine bằng TensorRT trực tiếp, không cần package `ultralytics`.

Quy trình dưới đây dành cho **một `.venv` mới trên Jetson Nano đã có JetPack 4.5**,
không phải hướng dẫn flash JetPack. Thực hiện trong Bash trên JetBot hoặc qua SSH;
dùng cùng host/container cho tất cả các bước. Dừng khi một lệnh báo lỗi, không bỏ qua
kiểm tra để chạy tiếp. Các bước khắc phục được tổng hợp từ lỗi đã gặp khi setup;
chưa có xác nhận toàn bộ quy trình đã chạy thành công từ đầu trên thiết bị sạch.

> [!IMPORTANT]
> Không nâng cấp Python hệ thống, CUDA hay TensorRT bằng pip. Không cài
> `opencv-python` / `opencv-python-headless` đè lên OpenCV của JetPack.
> Các wheel CUDA của NVIDIA và Python binding TensorRT phụ thuộc ABI của Python 3.6.

```mermaid
flowchart TD
    A["JetPack + APT dependencies"] --> B["uv · .venv · system-site-packages"]
    B --> C["Setuptools / Wheel / NumPy"]
    C --> D["Pin spidev 3.6 · cập nhật uv.lock"]
    D --> E["Sync runtime dependencies"]
    E --> F["PyTorch CUDA + torchvision"]
    F --> G["Kiểm tra runtime"]
    G --> H["Sync --group build"]
    H --> I["Export YOLOv5 · TensorRT engine"]
    style A fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    style G fill:#f0fdf4,stroke:#16a34a,color:#14532d
    style I fill:#f0fdf4,stroke:#16a34a,color:#14532d
```

### 1 · Kiểm tra hệ thống và cài thư viện native

```bash
uname -m
/usr/bin/python3 --version
head -n 1 /etc/nv_tegra_release
/usr/local/cuda/bin/nvcc --version
free -h
df -h .
```

Kỳ vọng `aarch64`, Python `3.6.9`, L4T `R32` revision `5.0`, CUDA `10.2`.
Nếu hệ thống khác cấu hình này, cần kiểm tra tính tương thích trước khi tiếp tục.

Cài các gói native để build JetBot, Pygame, PyGObject và các thư viện export:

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

Kiểm tra Python binding từ JetPack:

```bash
/usr/bin/python3 - <<'PY'
import cv2
import tensorrt as trt
print('OpenCV:', cv2.__version__)
print('TensorRT:', trt.__version__)
for line in cv2.getBuildInformation().splitlines():
    if 'GStreamer' in line:
        print(line.strip())
PY
```

TensorRT phải import được từ Python hệ thống; OpenCV phải có `GStreamer: YES`.
Nếu chưa đạt, sửa cài đặt JetPack trước khi tạo môi trường Python.

### 2 · Cài uv và tải đúng branch

Nếu chưa có uv, dùng [installer chính thức](https://docs.astral.sh/uv/getting-started/installation/):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv --version
```

Clone đúng branch chứa hướng dẫn này (không clone nhầm branch mặc định):

```bash
cd ~
git clone --branch refactor/for-comprehensive-reading \
  https://github.com/ToiLaKiet/the-patrol-jetbot.git
cd ~/the-patrol-jetbot/robot
```

Nếu đã có repo, chỉ cần vào thư mục `robot/` của bản checkout tương ứng.
Kiểm tra branch bằng `git branch --show-current` hoặc `git rev-parse --abbrev-ref HEAD`.
Không tự động ghi đè thay đổi local.

### 3 · Tạo `.venv` mới

Từ bước này, tất cả lệnh cài đặt chạy tại **`robot/`** (trừ khi có ghi chú khác).

```bash
export OPENBLAS_CORETYPE=ARMV8
export MAX_JOBS=1
export CMAKE_BUILD_PARALLEL_LEVEL=1

uv venv --python /usr/bin/python3 --system-site-packages --no-python-downloads
```

Nếu `.venv` đã tồn tại và đang dùng tốt, bỏ qua lệnh tạo môi trường.
Nếu thật sự cần tạo lại, sao lưu `.venv` cũ trước, không xóa môi trường đã build Torch:

```bash
# Chỉ chạy khi chủ động muốn tạo lại môi trường đã tồn tại.
mv .venv ".venv.backup-$(date +%Y%m%d-%H%M%S)"
uv venv --python /usr/bin/python3 --system-site-packages --no-python-downloads
```

Kiểm tra cấu hình:

```bash
cat .venv/pyvenv.cfg
.venv/bin/python --version
.venv/bin/python -c "import cv2, tensorrt; print(cv2.__version__, tensorrt.__version__)"
```

> [!IMPORTANT]
> `include-system-site-packages = true` cho `.venv` thấy OpenCV và TensorRT của JetPack.
> Với `.venv` đang có nhưng chưa bật tùy chọn này, có thể sửa bằng
> `sed -i 's/^include-system-site-packages = .*/include-system-site-packages = true/' .venv/pyvenv.cfg`
> rồi kiểm tra lại. Không cần symlink TensorRT nếu cơ chế này đã hoạt động.

`OPENBLAS_CORETYPE=ARMV8` giúp tránh lỗi nhận diện CPU của OpenBLAS trên Nano.
`MAX_JOBS=1` và `CMAKE_BUILD_PARALLEL_LEVEL=1` giới hạn song song với các backend có hỗ trợ;
việc build native vẫn có thể mất nhiều thời gian và cần thêm RAM/swap.
Có thể thêm biến OpenBLAS vào Bash để dùng ở các phiên SSH sau:

```bash
grep -qxF 'export OPENBLAS_CORETYPE=ARMV8' ~/.bashrc || \
  echo 'export OPENBLAS_CORETYPE=ARMV8' >> ~/.bashrc
```

### 4 · Bootstrap build tools và NumPy

Không chạy `uv sync` ngay sau khi tạo venv: Python 3.6 cần các build tools cũ
để build native extensions. Sử dụng đúng `setuptools==59.6.0` đã khai báo trong project.

```bash
uv pip install --python .venv/bin/python \
  --no-cache --link-mode copy --reinstall --only-binary=:all: \
  'setuptools==59.6.0' 'wheel==0.37.1' 'six==1.17.0' 'numpy==1.19.5'

.venv/bin/python - <<'PY'
import setuptools, pkg_resources, wheel, six, numpy
print('Setuptools:', setuptools.__version__)
print('Wheel:', wheel.__version__)
print('Six:', six.__version__)
print('NumPy:', numpy.__version__)
print('Build tools OK')
PY
```

### 5 · Pin spidev và chuẩn bị lockfile

`jetbot` phụ thuộc gián tiếp vào `spidev` qua `adafruit-ssd1306` và `adafruit-gpio`.
`spidev==3.8` yêu cầu `setuptools>=61.0` ở bước build, không tương thích Python 3.6.
Dùng `spidev==3.6` cho thiết bị này.

> [!NOTE]
> Ở bản branch được đối chiếu, `pyproject.toml` đã có group `build` nhưng `uv.lock`
> chưa chứa group này, và chưa pin `spidev`. Vì vậy cần cập nhật lockfile **một lần**.
> Nếu repo đã được cập nhật và có pin đúng, không cần thay đổi lại dependency.

Kiểm tra và thêm pin trực tiếp vào project nếu chưa có, chưa đồng bộ môi trường:

```bash
grep -n 'spidev' pyproject.toml || true
```

Nếu chưa có khai báo `spidev==3.6`, chạy:

```bash
uv add 'spidev==3.6; python_version < "3.7"' --frozen
```

Build riêng SPI để kiểm tra trước khi đồng bộ tất cả:

```bash
uv pip install --python .venv/bin/python \
  --no-build-isolation --no-cache --link-mode copy 'spidev==3.6'
.venv/bin/python -c "import spidev; print('SPI import OK')"
```

Tạo hoặc cập nhật lockfile bằng môi trường build đã bootstrap:

```bash
uv lock --no-build-isolation
uv lock --check

grep -A 2 '^name = "spidev"$' uv.lock
grep -A 2 '^name = "setuptools"$' uv.lock
grep -A 2 '^name = "pandas"$' uv.lock
```

Kỳ vọng lần lượt `3.6`, `59.6.0` và `1.1.5`. `--frozen` ở lệnh `uv add`
chỉ sửa khai báo, nên **phải** lock lại trước khi dùng `uv sync --locked`.
Kiểm tra `git diff -- pyproject.toml uv.lock` và lưu cả hai file đã cập nhật vào repo
khi quy trình được xác nhận. Không dùng `uv lock --upgrade` toàn bộ trên Nano.

Nếu resolve báo lỗi build từ package khác, xem mục xử lý lỗi bên dưới.

### 6 · Cài runtime dependencies

PyGObject có thể cần Pycairo đã cài trước khi build không cách ly:

```bash
uv pip install --python .venv/bin/python \
  --no-build-isolation --link-mode copy 'pycairo==1.20.1'

uv sync --locked --inexact --no-build-isolation --link-mode copy
```

`--no-build-isolation` dùng build tools trong `.venv`, tránh môi trường tạm
bị lỗi `six`/`pkg_resources` trên Python 3.6. `--inexact` giữ các package cài riêng
nếu không xung đột với lockfile. `--locked` ngăn tự động thay đổi lockfile.

Kiểm tra runtime trước khi cài model:

```bash
.venv/bin/python - <<'PY'
import numpy, pygame, spidev, jetbot, gi, cv2
print('Runtime imports OK')
PY
```

Import thành công không chứng minh camera, SPI/I2C hoặc motor đã hoạt động thực tế.

### 7 · Cài PyTorch/torchvision bằng uv

PyTorch/torchvision được cài riêng, chưa nằm trong `uv.lock`. Cặp đã chạy
trên Nano của dự án là **PyTorch 1.10.0 / torchvision 0.11.1**, CUDA build
**10.2**. Nếu đã có cặp này và kiểm tra GPU thành công, bỏ qua bước cài dưới đây.

<details>
<summary><strong>📦 Cài PyTorch/torchvision nếu môi trường chưa có</strong></summary>

Cài wheel Python 3.6 / ARM64 từ [hướng dẫn NVIDIA cho JetPack 4](https://forums.developer.nvidia.com/t/pytorch-for-jetson/72048/1276),
chạy trong `robot/`:

```bash
curl -fL --retry 3 https://nvidia.box.com/shared/static/fjtbno0vpo676a25cgvuqc1wty0fkkg6.whl \
  -o /tmp/torch-1.10.0-cp36-cp36m-linux_aarch64.whl &&
uv pip install --python .venv/bin/python \
  --link-mode copy /tmp/torch-1.10.0-cp36-cp36m-linux_aarch64.whl
```

Kiểm tra Torch trước khi build torchvision:

```bash
.venv/bin/python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available()); assert torch.cuda.is_available()"
```

Với torchvision, build từ [tag v0.11.1](https://github.com/pytorch/vision/tree/v0.11.1)
sau khi cài Torch. Giữ dependency hiện tại bằng `--no-deps`:

```bash
uv pip install --python .venv/bin/python 'setuptools==59.6.0' 'wheel==0.37.1' &&
MAX_JOBS=1 BUILD_VERSION=0.11.1 FORCE_CUDA=1 TORCH_CUDA_ARCH_LIST=5.3 \
  uv pip install -v --python .venv/bin/python --no-deps --no-build-isolation \
  --link-mode copy 'git+https://github.com/pytorch/vision.git@v0.11.1'
```

`5.3` là compute capability của Jetson Nano. Build có thể mất hàng chục phút hoặc hơn.
Nếu màn hình đứng ở `Preparing packages`, mở terminal SSH khác để kiểm tra:

```bash
ps -eo pid,etime,pcpu,pmem,comm --sort=-pcpu | head -15
free -h
swapon --show
```

Nếu `cc1plus`, `nvcc` hoặc `gcc` vẫn hoạt động thì chưa có dấu hiệu build bị treo.

</details>

### 8 · Kiểm tra AI runtime

```bash
OPENBLAS_CORETYPE=ARMV8 .venv/bin/python - <<'PY'
import numpy as np
import torch
import torchvision
import tensorrt as trt
import cv2
print('NumPy:', np.__version__)
print('PyTorch:', torch.__version__)
print('Torchvision:', torchvision.__version__)
print('TensorRT:', trt.__version__)
print('OpenCV:', cv2.__version__)
print('CUDA:', torch.cuda.is_available())
print('NumPy bridge:', torch.from_numpy(np.zeros(3)))
assert torch.cuda.is_available(), 'CUDA unavailable'
x = torch.ones(3, device='cuda')
print('CUDA tensor:', x.cpu())
from torchvision.ops import nms
boxes = torch.tensor([[0., 0., 10., 10.]], device='cuda')
scores = torch.tensor([0.9], device='cuda')
print('Torchvision CUDA NMS:', nms(boxes, scores, 0.5).cpu())
PY
```

Kiểm tra CUDA NMS để phát hiện trường hợp torchvision chỉ build được CPU extensions.

### Tải trọng số mô hình

Từ thư mục gốc repo, tạo thư mục lưu checkpoint trước:

```bash
mkdir -p robot/checkpoints
```

Hoặc nếu đang ở `robot/`, dùng `mkdir -p checkpoints`.
Trước khi chạy định vị hoặc Repeat, tải hai checkpoint `.pth` do PlaceNav cung cấp
và lưu theo đường dẫn mặc định của JetBot:

| Mô hình | Link tải | Đường dẫn lưu từ thư mục repo |
| --- | --- | --- |
| GNM Large | [Tải checkpoint](https://drive.google.com/file/d/1WluphDqeTY5eTGp98Nkc3St6fr9PyrA5/view?usp=drive_link) | `robot/checkpoints/gnm_large.pth` |
| CosPlace độ phân giải thấp | [Tải checkpoint](https://drive.google.com/file/d/1M1rvlRYiV9F0VHKggAOyzun4PwGFTlZ1/view?usp=sharing) | `robot/checkpoints/efficientnet_85x85.pth` |

Đổi tên file tải về cho khớp bảng trên và lưu vào `robot/checkpoints/`.
Có thể thử tải trực tiếp từ Bash tại `robot/`:

```bash
mkdir -p checkpoints
curl -fL --retry 3 \
  'https://drive.google.com/uc?export=download&id=1WluphDqeTY5eTGp98Nkc3St6fr9PyrA5&confirm=t' \
  -o checkpoints/gnm_large.pth
curl -fL --retry 3 \
  'https://drive.google.com/uc?export=download&id=1M1rvlRYiV9F0VHKggAOyzun4PwGFTlZ1&confirm=t' \
  -o checkpoints/efficientnet_85x85.pth
ls -lh checkpoints/*.pth
file checkpoints/*.pth
```

Google Drive có thể trả HTML xác nhận hoặc trang giới hạn tải thay vì checkpoint.
Nếu `file` báo HTML, tải bằng trình duyệt từ link gốc rồi chép qua SCP; không load file HTML bằng Torch.
Chỉ load checkpoint từ nguồn tin cậy vì định dạng PyTorch cũ có thể thực thi mã khi deserialize.

Khi chạy từ `robot/`, có thể chọn đường dẫn khác bằng `--checkpoint` (CosPlace)
và `--gnm-checkpoint` (GNM). Bản JetBot dùng `robot/checkpoints/`, khác với
`src/model_weights/` trong hướng dẫn PlaceNav gốc.

#### YOLOv5s v6.1 — checkpoint cho phát hiện người

Các bước dưới đây chạy trong **`robot/`**. Tải checkpoint COCO chính thức:

```bash
mkdir -p checkpoints .cache
curl --fail --location --retry 3 \
  --output checkpoints/yolov5s.pt \
  https://github.com/ultralytics/yolov5/releases/download/v6.1/yolov5s.pt
```

Dùng source export cùng phiên bản v6.1. Bản này hỗ trợ Python 3.6.2+ và có
nhánh export cho TensorRT 7:

```bash
if [ ! -d .cache/yolov5 ]; then
  git clone --branch v6.1 --depth 1 https://github.com/ultralytics/yolov5.git .cache/yolov5
fi
git -C .cache/yolov5 describe --tags --always
```

Kết quả phải là `v6.1`; nếu cache là phiên bản khác, checkout đúng tag hoặc dùng thư mục mới
với `--yolov5-dir`. Không lấy `main` của YOLOv5 để export trên Python 3.6.

##### Cài dependency group `build`

`uv sync` mặc định không cài group `build`. Những package sau được dùng khi export model,
không phải khi chạy TensorRT engine đã build:

| Package | Phiên bản |
| --- | --- |
| Matplotlib | 3.3.4 |
| Pandas | 1.1.5 |
| Requests | 2.27.1 |
| SciPy | 1.5.4 |
| tqdm | 4.64.1 |
| Seaborn | 0.11.2 |
| ONNX | 1.11.0 |
| Protobuf | 3.19.6 |
| Psutil | 5.9.8 |

Chuẩn bị một số package thường cần ở bước build (không cài chồng OpenCV/Torch):

```bash
uv pip install --python .venv/bin/python \
  --no-build-isolation --link-mode copy \
  'numpy==1.19.5' 'pandas==1.1.5' 'requests==2.27.1' 'protobuf==3.19.6'

OPENBLAS_CORETYPE=ARMV8 MAX_JOBS=1 CMAKE_BUILD_PARALLEL_LEVEL=1 \
  uv sync -v --locked --inexact --no-build-isolation --link-mode copy --group build
```

Matplotlib, ONNX và các package native có thể phải build từ source nếu không có wheel ARM64.
Không cài toàn bộ `requirements.txt` của upstream YOLOv5 vì có thể thay đổi OpenCV và Torch.
Nếu một package thiếu build dependency, cài dependency đó tương thích Python 3.6
rồi chạy lại lệnh sync; không bỏ qua lỗi để build engine.

##### Kiểm tra toàn bộ môi trường

```bash
OPENBLAS_CORETYPE=ARMV8 .venv/bin/python - <<'PY'
import importlib
import sys
modules = [
    'numpy', 'torch', 'torchvision', 'tensorrt', 'cv2', 'jetbot',
    'spidev', 'pygame', 'gi', 'yaml', 'PIL', 'setuptools', 'wheel', 'six',
    'pandas', 'matplotlib', 'psutil', 'scipy', 'seaborn', 'onnx',
    'google.protobuf', 'requests', 'tqdm'
]
failed = []
for name in modules:
    try:
        m = importlib.import_module(name)
        print('[OK] {} {}'.format(name, getattr(m, '__version__', '')))
    except Exception as exc:
        failed.append(name)
        print('[FAILED] {}: {}'.format(name, exc))
if failed:
    sys.exit('Missing/broken modules: ' + ', '.join(failed))
import torch
assert torch.cuda.is_available(), 'CUDA unavailable'
print('Environment OK')
PY

uv pip check --python .venv/bin/python
```

`uv pip check` kiểm tra dependency metadata; các import và phép toán CUDA kiểm tra runtime thực tế.
Cần đọc và xử lý các xung đột liên quan project nếu có.

##### Build TensorRT Engine

```bash
OPENBLAS_CORETYPE=ARMV8 uv run --no-sync python src/humandetector/build_engine.py
```

Script nhận `checkpoints/yolov5s.pt`, export ONNX rồi build TensorRT FP16,
input cố định 320×320, batch 1. Hai file được lưu cạnh checkpoint:
`checkpoints/yolov5s.onnx` và `checkpoints/yolov5s.engine`.
Có thể chọn checkpoint/source khác bằng đối số đường dẫn và `--yolov5-dir`;
chọn kích thước input bằng `--imgsz` (ví dụ `224`). Build có thể ghi đè file cũ.

```bash
ls -lh checkpoints/yolov5s.{pt,onnx,engine}
```

Build trên JetBot hoặc máy cùng model GPU và phiên bản TensorRT. Chỉ cần build
một lần; `HumanDetector()` mặc định load `checkpoints/yolov5s.engine`, tự đọc
kích thước input, lọc lớp `person` và trả bounding box có confidence cao nhất
trong tọa độ ảnh camera gốc. Khi không có người, trả `(False, None, None)`.

Pipeline chưa được chạy thử hoàn chỉnh trên Nano; cần đo thời gian khi chạy cùng CosPlace/GNM.
Trong `--live`, worker TensorRT đọc ảnh mới theo `--frame-rate`, gửi timestamp,
bounding box và confidence qua queue riêng. Khi thấy người, vòng chính chỉ in
`HUMAN: timestamp=... box=... confidence=...`, motor tiếp tục theo navigation.
Navigation không chờ kết quả detector. Kết quả quá hạn bị bỏ qua; detector lỗi
thì báo lỗi và dừng riêng worker detection, không kết thúc navigation.
Source và checkpoint upstream: [YOLOv5 v6.1](https://github.com/ultralytics/yolov5/tree/v6.1).

> [!WARNING]
> Phát hiện người hiện chỉ phục vụ quan sát/logging, **không phải cơ chế tránh va chạm
> hoặc dừng khẩn cấp**. Không thử robot gần người nếu chưa có safety phù hợp.

### 🧰 Xử lý lỗi cài đặt

<details>
<summary><strong>spidev 3.8 / setuptools &gt;= 61.0 không tương thích Python 3.6</strong></summary>

Thực hiện bước 5 để pin `spidev==3.6` trong project, cập nhật lockfile và build riêng.
Chỉ cài `spidev==3.6` vào venv mà không cập nhật lockfile sẽ khiến sync chọn lại bản cũ.

</details>

<details>
<summary><strong>setuptools thiếu six hoặc pkg_resources.py31compat</strong></summary>

Khôi phục build tools đúng phiên bản lockfile, không xóa `.venv`:

```bash
uv pip install --python .venv/bin/python \
  --reinstall --no-cache --link-mode copy --only-binary=:all: \
  'setuptools==59.6.0' 'wheel==0.37.1' 'six==1.17.0'
.venv/bin/python -c "import setuptools, pkg_resources, six, wheel; print(setuptools.__version__)"
```

Nếu import vẫn lỗi, kiểm tra package còn sót, đường dẫn thực tế và các phiên bản:

```bash
.venv/bin/python -c "import sys; print('\n'.join(sys.path))"
uv pip show --python .venv/bin/python setuptools six wheel
ls -ld .venv/lib/python3.6/site-packages/{setuptools*,pkg_resources*,six*}
```

Không tiếp tục sync nếu build tools vẫn lỗi. Chỉ dọn file thuộc `.venv` sau khi xác định
chính xác file xung đột; không sửa setuptools trong `/usr/lib/python3/dist-packages`.
Sử dụng `--no-build-isolation` khi lock/sync/build để dùng build tools đã cài.

</details>

<details>
<summary><strong>NumPy missing / numpy.core.multiarray failed to import</strong></summary>

```bash
export OPENBLAS_CORETYPE=ARMV8
uv pip install --python .venv/bin/python --only-binary=:all: \
  --reinstall --link-mode copy 'numpy==1.19.5'
.venv/bin/python -c "import numpy as np, torch; print(np.__version__, torch.from_numpy(np.zeros(3)))"
```

Nếu import báo thiếu shared library, đọc traceback và kiểm tra các gói native ở bước 1.
Không tự động nâng NumPy lên phiên bản không hỗ trợ Python 3.6.

</details>

<details>
<summary><strong>ModuleNotFoundError: tensorrt / cv2</strong></summary>

```bash
/usr/bin/python3 -c "import cv2, tensorrt; print(cv2.__version__, tensorrt.__version__)"
grep include-system-site-packages .venv/pyvenv.cfg
```

Nếu Python hệ thống import được nhưng venv không import được, bật system-site-packages như bước 3.
Nếu Python hệ thống không import được TensorRT, kiểm tra `dpkg -l | grep -E 'tensorrt|nvinfer'`
và `sudo apt install python3-libnvinfer` từ kho JetPack tương ứng.

</details>

<details>
<summary><strong>ModuleNotFoundError: pandas / matplotlib / onnx / psutil</strong></summary>

Các package này nằm trong group `build`. Đồng bộ bằng:

```bash
uv sync --locked --inexact --no-build-isolation --link-mode copy --group build
```

Nếu cần kiểm tra riêng Pandas có thể dùng:

```bash
uv pip install --python .venv/bin/python --only-binary=:all: 'pandas==1.1.5'
```

Không nhầm `Resolved ... packages` với cài đặt thành công tất cả package.
Nếu sync bị lỗi giữa chừng, môi trường có thể chỉ được cài một phần.

</details>

<details>
<summary><strong>Build Matplotlib / ONNX / torchvision quá lâu hoặc bị Killed</strong></summary>

```bash
free -h
swapon --show
df -h .
ps -eo pid,etime,pcpu,pmem,comm --sort=-pcpu | head -15
```

Có thể kiểm tra nhiệt độ và bộ nhớ bằng `tegrastats`.
Giữ `MAX_JOBS=1`, `CMAKE_BUILD_PARALLEL_LEVEL=1`, bổ sung `-v` để xem log chi tiết.
Nếu bị hết RAM, cân nhắc cấu hình swap trên bộ lưu trữ phù hợp; không tự tạo swap khi chưa
kiểm tra dung lượng, zram/swap hiện có và độ bền thẻ SD.
Nếu thiếu wheel, cần build đúng phiên bản từ source và chuẩn bị native dependencies.
Không xóa cache toàn bộ vì có thể làm mất wheel torchvision đã build.

</details>

Tài liệu liên quan: [uv — Locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/),
[uv — Build isolation](https://docs.astral.sh/uv/concepts/projects/config/),
[Matplotlib 3.3.4 — Installation](https://matplotlib.org/3.3.4/users/installing.html).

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
