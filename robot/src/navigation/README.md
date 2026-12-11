# Navigation

[main.py](main.py) chạy **định vị bằng CosPlace + Bayesian filter**. Thêm
`--navigate` để nối **chọn subgoal → GNM predict waypoints → controller → `(v, w)`**
trên chuỗi ảnh. `--live` chạy camera trực tiếp → navigation → safety → motor.

Thư mục `navigation/` chứa pipeline và giao diện dùng chung. Các implementation
CosPlace, Bayesian, GNM và controller normalized nằm tại
[placenavigation/](../placenavigation/README.md); `main.py` chọn các implementation
này làm cấu hình mặc định.

| Phần | File | Trạng thái |
| --- | --- | --- |
| Localizer API | [localizer.py](localizer.py) | Vector posterior theo thứ tự node, kiểm tra tổng xác suất bằng 1 |
| Planner API | [planner.py](planner.py) | Preprocess/context và dự đoán waypoint; adapter hiện tại là GNMPlanner |
| Inference/định vị | [inference.py](../placenavigation/inference.py) | Đọc map, trích descriptor và tìm node từ frame BGR |
| Place recognition | [place_recognition/](../placenavigation/place_recognition/) | CosPlace/EfficientNet-B0 và Bayesian filter, không phụ thuộc ROS/odometry |
| Lõi điều hướng topomap | [navigate.py](navigate.py) | Context → posterior → node/subgoal → waypoint → controller |
| Ảnh và topomap | [images.py](images.py) | Đọc ảnh BGR và danh sách ảnh có tên số theo thứ tự |
| Predict waypoints | [gnm.py](../placenavigation/gnm.py) | Nạp GNM Large và chạy inference; không cần checkout PlaceNav hoặc gnm_train |
| PD controller → `(v, omega)` | [pd_controller.py](pd_controller.py) | Đã nối với predict và motor qua `--live` |
| Điều phối Repeat | [live/session.py](live/session.py) | Khởi động hai worker, đọc queue và dọn tài nguyên |
| Worker inference | [live/workers.py](live/workers.py) | Lấy ảnh, warm-up, navigation và human detection; không điều khiển motor |
| Giám sát Repeat | [live/monitor.py](live/monitor.py) | Vòng chính gọi kiểm tra camera/timeout/posterior và áp dụng lệnh motor |
| Safety | [safety.py](../safety/safety.py) | `--live` kiểm tra tuổi ảnh/waypoint, posterior và giới hạn vận tốc |
| `(v, omega)` → hai bánh | [motors.py](../hardware/motors.py) | `--live` gọi `JetMotors.drive()` với hiệu chỉnh bắt buộc |

`LiveState` trong `live/monitor.py` chỉ được vòng chính cập nhật, chứa deadline
khởi động, lệnh hợp lệ gần nhất và lý do chờ khởi động. Giám sát là các hàm được
vòng chính gọi, không tạo thêm thread. Hai worker truyền dữ liệu qua hai queue
riêng; human detection chỉ xuất bounding box, không tác động đến motor.

Chạy từ `robot/`:

```sh
uv run --no-sync python src/navigation/main.py \
  --topomap-dir topomaps/route_a \
  --query teach/run_.../images
```

Thay `run_...` bằng thư mục ảnh thực tế. `--query` nhận một ảnh hoặc một thư mục
ảnh có tên số (JPEG/PNG), được đọc theo thứ tự số. Topomap phải có chỉ số node
liên tiếp từ 0, chẳng hạn `0.jpg`, `1.jpg`, …

Checkpoint mặc định là `checkpoints/efficientnet_85x85.pth`, chọn file khác bằng
`--checkpoint`. Mặc định chạy CUDA; dùng `--device cpu` để kiểm tra trên CPU.
Model được dựng từ source CosPlace đi kèm, không cần thư mục PlaceNav gốc và
không tải thêm trọng số ImageNet. Dùng PyTorch/torchvision đã cài cho JetBot.

Mỗi ảnh query in một dòng:

```text
000025.jpg -> node=1 posterior=0.9234 time_ms=50.2
```

`node` là node gần nhất theo bộ lọc, chưa phải subgoal. `posterior` là xác suất
chuẩn hóa trong các node của map, không phải ngưỡng tin cậy đã hiệu chỉnh để
cho phép chạy motor hay xác nhận đến đích. Thời gian gồm preprocessing và match,
không gồm đọc JPEG hoặc nạp model/trích descriptor map lúc khởi động.

Descriptor map giữ trong RAM theo đúng thứ tự node và được tính lại mỗi lần
khởi chạy; chưa có cache HDF5. Cả ảnh map và query dùng chung
[utils.preprocess_frame](../utils.py). CLI xử lý từng ảnh theo thứ tự, không mô
phỏng thời gian phát lại. Thử lại trên ảnh Teach chỉ là kiểm tra kết nối;
đánh giá định vị cần ảnh của một lượt đi lại độc lập.

API định vị dùng lại cho camera JetBot:

```python
from placenavigation.inference import PlaceRecognition

localizer = PlaceRecognition("topomaps/route_a", "checkpoints/efficientnet_85x85.pth")
node, posterior = localizer.match(frame)  # frame BGR uint8, HWC
```

Tạo một localizer cho mỗi phiên và gọi `match()` một lần cho mỗi frame mới,
theo thứ tự thời gian để giữ trạng thái Bayesian. Các mặc định theo CLI PlaceNav:
`delta=10`, transition window `[-1, 2)`. Map một node/descriptor trùng được xử lý
không sinh NaN; trường hợp không phân biệt được có thể trả phân bố đều.

Lệnh dùng `--query` không khởi tạo camera hoặc motor.

## Repeat trực tiếp → motor

Chạy từ `robot/`, dùng `--live` thay `--query`. Không cần thêm `--navigate`.
Thay các giá trị `<...>` bằng số đã đo/kiểm tra, không gõ nguyên dấu ngoặc:

```sh
uv run --no-sync python src/navigation/main.py \
  --live --topomap-dir topomaps/route_a \
  --max-v 0.10 --max-w 0.60 --max-duty 0.10 \
  --wheelbase <khoang_cach_hai_banh_m> \
  --v-full <van_toc_banh_o_duty_1_m_s> \
  --min-posterior <nguong_da_kiem_tra_tren_tuyen>
```

`wheelbase` tính bằng mét; `v_full` là vận tốc bánh ước lượng ở duty=1 theo
mô hình tuyến tính của motor, có thể suy ra từ phép đo ở duty thấp.
Không cần chạy bánh ở duty=1 để đo. `min_posterior` thuộc (0, 1], phải chọn bằng
lượt đi lại độc lập; posterior cao vẫn có thể định vị sai. Các giới hạn vận tốc
trên chỉ minh họa. Kê bánh kiểm tra chiều quay trước khi chạy dưới đất.

Model và descriptor map được nạp trước khi mở phần cứng. `PatrolJet` quản lý
camera/motor; motor đứng yên khi warm-up và gom context 6 ảnh. CosPlace và GNM
được chạy warm-up trong chính thread inference **trước khi mở camera**;
warm-up dùng ảnh map, không cập nhật Bayesian belief hoặc đưa ảnh vào context.
Vòng chính mở camera sau khi warm-up hoàn tất rồi mới cho phép gom context.
Log in thời gian warm-up để phân biệt khởi động chậm với lỗi camera.
Camera lấy timestamp monotonic
từ callback frame mới, không làm mới timestamp khi đọc lại cùng frame. Timestamp
này là lúc callback tới CPU, không phải lúc phơi sáng của cảm biến.

Inference chạy ở thread nền, kết quả đi qua hàng đợi tối đa một phần tử.
Chỉ vòng chính được ghi motor: kiểm tra an toàn → `SafetyLayer.filter()` →
`JetMotors.drive()`. Vòng chính kiểm tra khoảng 20 ms một lần khi chờ inference.
`--command-timeout` mặc định 1 giây, tính từ timestamp ảnh tạo waypoint;
không gia hạn bằng việc gửi lại vận tốc cũ. `--startup-timeout` mặc định 30 giây
cho warm-up; sau khi `camera.start()` trả về, thời hạn được đặt lại thành
30 giây để nhận callback đầu tiên, chuẩn bị map, gom context và chờ waypoint hợp lệ đầu.
Log ghi riêng thời gian mở camera; thời gian mở driver không trừ vào ngân sách
chờ frame/waypoint đầu. Motor vẫn dừng trong giai đoạn này.
Sau khi có callback đầu tiên, ảnh camera ngừng cập nhật bị chặn theo `--command-timeout`,
và waypoint đầu tiên vẫn phải mới trong giới hạn đó trước khi được gửi tới motor.
Trong lúc chờ waypoint hợp lệ đầu, kết quả quá hạn hoặc posterior dưới ngưỡng
được bỏ qua; motor tiếp tục dừng và chờ kết quả mới trong cùng ngân sách startup.
Kết quả bị bỏ không gia hạn thời hạn này. Sau lệnh hợp lệ đầu tiên, waypoint quá
hạn hoặc mất định vị làm dừng motor và kết thúc phiên như bình thường.
Nếu hai ảnh đưa vào model cách nhau quá `--command-timeout`, context cũ bị
xóa và phải gom đủ 6 ảnh mới trước khi dự đoán lại. Lúc khởi động, motor vẫn
dừng trong khi gom lại context; quá trình này không gia hạn startup.
Sau lệnh hợp lệ đầu, watchdog motor vẫn kiểm tra tuổi waypoint trong lúc worker
gom ảnh. Callback camera ngừng cập nhật vẫn báo `CAMERA_LOST`.
Đây là ngưỡng dừng lỗi, không phải
cam kết đạt 5 Hz; cần đo timing thực tế trên Nano.

Phiên dừng khi callback camera ngừng, hết hạn startup,
model/controller/motor báo lỗi, tới goal hoặc `Ctrl+C`. Sau lệnh hợp lệ đầu,
ảnh/waypoint quá hạn hoặc posterior dưới ngưỡng cũng làm kết thúc phiên.
Motor được dừng trước khi đóng camera. Điều kiện goal hiện vẫn là `node == goal`
ở một quan sát, có thể dừng sớm do định vị sai.

CLI `--live` nạp `robot/checkpoints/yolov5s.engine` bằng `HumanDetector` và truyền
vào `run_live`. Worker TensorRT chờ camera sẵn sàng, chỉ xử lý frame có timestamp
mới, lấy mẫu tối đa theo `--frame-rate` và gửi kết quả qua queue riêng. Bounding
box theo tọa độ ảnh camera gốc. Khi phát hiện người, vòng chính chỉ in timestamp,
bounding box, confidence và thời gian inference; motor tiếp tục theo navigation.
Navigation không chờ detector. Kết quả quá hạn theo `--command-timeout` bị bỏ qua;
detector lỗi (`HUMAN_DETECTOR_ERROR`) thì báo lỗi và dừng riêng worker detection,
không kết thúc navigation. Chỉ vòng chính gửi lệnh motor. Hai worker dùng chung
GPU nên cần đo độ trễ thực tế khi chạy đồng thời; watchdog navigation vẫn áp dụng.

Chưa giám sát pin, tránh vật cản hoặc tiếp quản joystick trong chế độ này.
Watchdog Python không bảo vệ được khi toàn tiến trình/GIL/driver bị treo hoặc
tiến trình bị kill cứng; cần watchdog phía motor cho trường hợp đó. Callback vẫn
chạy nhưng lặp nội dung ảnh cũng chưa được phát hiện. Chưa kiểm chứng trên JetBot thật.

Kiểm tra motor giả, camera giả và timeout:

```sh
uv run --no-sync python scripts/check_live_navigation.py
```

Nếu báo `CAMERA_LOST`, kiểm tra stream độc lập, không khởi tạo motor hoặc model:

```sh
uv run --no-sync python scripts/check_camera.py
```

Script quan sát callback 5 giây, in số lần thấy timestamp mới, tuổi frame cuối
và trạng thái thread capture (nếu backend cung cấp). Nó báo lỗi nếu không nhận
được nhiều frame mới hoặc frame cuối quá hạn. Lỗi live phân biệt chưa nhận
callback đầu tiên với callback đã ngừng cập nhật; không dùng lại ảnh cũ để bỏ qua lỗi.

## Giao diện localizer và planner

`main.py --stack placenav` chọn `PlaceRecognition` (CosPlace + Bayesian),
`GNMPlanner` và `navigation.pd_controller.waypoint_to_velocity`.
`placenav` là stack mặc định, nên các lệnh cũ không cần bổ sung tham số.
Chế độ chỉ định vị không nạp planner; `--navigate` và `--live` nạp cả bộ.

```sh
uv run --no-sync python src/navigation/main.py --stack placenav \
  --topomap-dir topomaps/route_a --query teach/run_.../images
```

Để đổi model, triển khai hai giao diện rồi truyền các instance vào `navigate()`
hoặc `run_live()`; phần điều phối live và giám sát motor dùng chung.

| Giao diện | Đầu vào / đầu ra |
| --- | --- |
| `Localizer.map_paths` | Ảnh topomap theo thứ tự node |
| `localizer.localize(frame)` | Ảnh BGR → vector posterior `[N]`, mỗi phần tử trong `[0,1]`, tổng bằng 1 |
| `localizer.warmup(frame)` | Khởi động inference, không cập nhật belief |
| `Planner.context_size` | Số ảnh quá khứ; context còn bao gồm ảnh hiện tại |
| `Planner.num_waypoints` | Số waypoint đầu ra |
| `planner.prepare_frame(frame)` | Ảnh BGR → dữ liệu dành riêng cho model |
| `planner.predict(context, goal)` | Context cũ → mới và goal đã preprocess → NumPy `[K,2]` hoặc `[K,4]` |
| `planner.warmup(frame)` | Chạy thử planner; mặc định lặp ảnh để tạo đủ context |

Waypoint dùng `[x,y]` hoặc `[x,y,cos_yaw,sin_yaw]`, trục x hướng tới trước,
y hướng trái. Đơn vị tọa độ phải khớp controller được truyền vào pipeline.
Cặp mặc định là `GNMPlanner` và `navigation.pd_controller.waypoint_to_velocity`:
nhân vị trí normalized với `max_v/frame_rate` để đổi sang mét. Model dùng đơn vị
khác có thể truyền controller riêng có cùng chữ ký:
`controller(waypoint, max_v, max_w, frame_rate) -> (v, w)`.

`navigate()`, `run_live()` và `PatrolJet.run_navigation()` yêu cầu truyền
`controller=` rõ ràng. `main.py` chọn cặp model/controller mặc định; các module
pipeline khác không import implementation PlaceNav. Các hàm đọc ảnh/map dùng
chung nằm trong `images.py`.

`navigate()` chọn node bằng argmax posterior và giữ logic lookahead/goal. Đây vẫn
là navigation theo topomap; thay model không tự đổi chính sách chọn subgoal.
Không truyền raw GNM model vào `navigate()`/`run_live()` nữa; dùng `GNMPlanner`.
Trường debug `distance` của GNM không còn trong output chung; timing model dùng
khóa `planner` thay cho các khóa `batch` và `gnm`. API `PlaceRecognition.match()`
vẫn có cho code cũ, trả `(node, xác suất tại node)`; mỗi ảnh chỉ gọi một trong
`match()` hoặc `localize()` để không cập nhật Bayesian hai lần.

### Thay Localizer hoặc Planner khác

1. Đặt implementation model mới trong package riêng ở `robot/src/`, tương tự
   `placenavigation/`. Kế thừa `navigation.localizer.Localizer` hoặc
   `navigation.planner.Planner` và đáp ứng hợp đồng trong bảng trên. Có thể thay
   riêng một module, không bắt buộc thay cả hai.
2. Thêm tên stack vào `choices` của `--stack` và thêm nhánh trong
   `main.py:build_stack(args)`, trả `(localizer, planner, controller)` tương ứng.
   Với chế độ chỉ định vị, không nạp planner và trả `None` ở vị trí đó.
   Các nhánh chạy dùng chung kết quả này, không cần sửa `navigate()` hoặc live.
3. Chọn controller khớp đơn vị waypoint và truyền bằng `controller=`. Planner
   trả tọa độ mét không được dùng trực tiếp controller normalized của GNM.
4. Hiệu chỉnh lại `--min-posterior` cho localizer mới và đo độ trễ để đặt
   `--command-timeout` phù hợp. Cùng là xác suất nhưng độ tin cậy giữa các model
   không mặc nhiên tương đương.

`localize()` nhận từng ảnh BGR theo thời gian, trả một vector `[N]` cho ảnh đó;
thứ tự phần tử phải khớp `map_paths`. Warm-up localizer không được làm tiến trạng
thái định vị. Planner nhận context cũ → mới, gồm `context_size` ảnh quá khứ và
ảnh hiện tại; các waypoint đầu ra phải hữu hạn.

Giữ nguyên `navigate`, live và giám sát motor khi model mới vẫn dùng topomap,
posterior theo node và ảnh subgoal. Model xuất thẳng vận tốc hoặc không dùng
topomap cần một pipeline phù hợp khác. CLI hiện chưa có `--planner` hay
`--localizer`; chỉ thêm lựa chọn khi đã có implementation thứ hai cần sử dụng.

## Bayesian + GNM → `(v, w)`

Chạy từ `robot/`, với ít nhất 6 ảnh Teach theo thứ tự cũ → mới:

```sh
uv run --no-sync python src/navigation/main.py \
  --navigate --topomap-dir topomaps/route_a --query teach/run_.../images \
  --gnm-checkpoint checkpoints/gnm_large.pth --max-v 0.10 --max-w 0.60
```

Giới hạn trên chỉ minh họa, chưa hiệu chỉnh cho JetBot. `--checkpoint` vẫn là
checkpoint CosPlace; `--gnm-checkpoint` là checkpoint GNM Large tải từ README
PlaceNav. Loader GNM đọc model/optimizer pickled trên CPU rồi nạp trọng số vào
kiến trúc GNM cục bộ và chuyển sang device. Chỉ dùng checkpoint từ nguồn tin cậy.
Không cần cài `gnm_train`, ROS hoặc tải thêm trọng số ImageNet.

Sau 6 ảnh đầu, mỗi ảnh mới cho một kết quả:

```text
t=1.000 node=0 posterior=0.9234 subgoal=1 v=0.090030 w=0.217337 goal=False time_ms=... waypoint=[...]
```

Các giá trị trên minh họa định dạng. Lõi dùng lại Bayesian đã có, khởi tạo belief
từ query đầu tiên sau khi đủ context, không dùng sliding window hoặc start node.
`--lookahead` mặc định 1, `--target-waypoint-idx` mặc định 2 (waypoint thứ ba),
`--goal-node-idx` mặc định -1 (node cuối), `--frame-rate` mặc định 5 Hz.
Ảnh topomap được tiền xử lý và giữ trên CPU; chỉ ảnh subgoal được chuyển tới device
ở mỗi lần predict. Waypoint normalized đi thẳng vào controller, scale một lần bên trong.

Log `--navigate` và `--live` còn có `timings_ms` để tìm bước chậm: `preprocess`
là chuẩn bị frame context, `localize` là định vị và kiểm tra posterior,
`planner` gồm ghép context/chuyển device, forward, kiểm tra output và lấy
kết quả về CPU, `controller` đổi waypoint thành vận tốc. Đây là thời gian từng
bước trong pipeline, không phải benchmark forward GPU riêng.
Nếu `CMD_TIMEOUT`, xem tuổi waypoint và thời gian từng bước; lệnh dự đoán in
trước kiểm tra safety chưa có nghĩa motor đã nhận lệnh. Posterior dưới ngưỡng
vẫn chặn motor ngay cả khi waypoint đủ mới.

CLI đọc ảnh nhanh nhất có thể, dùng timestamp giả định `index / frame_rate`;
không phát lại theo thời gian thực và không đọc `samples.csv`. Để đánh giá timing
hoặc nối camera, cần cung cấp timestamp thu ảnh thực và kiểm tra độ mới của ảnh.
Không dùng ảnh topomap đã lấy mẫu 2 giây làm context thay cho ảnh quan sát liên tiếp.

API của lõi nhận iterable `(timestamp_seconds, frame_BGR)`:

```python
from placenavigation.planner import GNMPlanner
from navigation.navigate import navigate
from navigation.pd_controller import waypoint_to_velocity

planner = GNMPlanner("checkpoints/gnm_large.pth", device="cuda")
# localizer là PlaceRecognition được tạo một lần cho phiên; observations là ảnh mới có timestamp.
for result in navigate(observations, localizer, planner, max_v=0.10, max_w=0.60,
                       controller=waypoint_to_velocity):
    print(result["node"], result["subgoal"], result["v"], result["w"])
```

Context giữ 6 ảnh, bỏ qua timestamp trùng và từ chối timestamp lùi/NaN/Inf.
Tham số API `max_context_gap` mặc định `None` cho replay; Repeat truyền giới hạn
từ safety để bỏ context gián đoạn và gom lại ảnh mới.
Kết quả gồm node, `posterior` tại node được chọn, vector `posteriors` đầy đủ,
subgoal, toàn bộ waypoint, waypoint được chọn,
`v`, `w`, `reached_goal` và thời gian xử lý. Tới đích theo điều kiện `node == goal`
thì trả `(0, 0)` và kết thúc, không phát thêm dự đoán chuyển động.
Đây chưa phải tiêu chí dừng đã kiểm chứng trên robot; posterior chưa có ngưỡng tin cậy.
Lỗi ảnh/model/controller được báo lên bên gọi; bên điều khiển motor phải dừng khi lỗi.
Lõi không mở camera/motor, không chạy watchdog và không tự đảm bảo nhịp 5 Hz.

Kiểm tra CPU, không mở phần cứng:

```sh
uv run --no-sync python scripts/check_navigation.py
```

Script kiểm tra loader/checkpoint, thứ tự context, Bayesian, subgoal, scale,
điều kiện goal và dữ liệu lỗi. Bài kiểm tra forward checkpoint thật được bỏ qua
nếu chưa có `checkpoints/gnm_large.pth`.

## Waypoint normalized → vận tốc

`waypoint_to_velocity(waypoint, max_v, max_w, frame_rate=5.0)` nhận **một**
waypoint GNM chưa scale: `[x, y]` hoặc `[x, y, cos_yaw, sin_yaw]`.
`x` hướng trước, `y` và vận tốc quay dương hướng trái. Hàm trả `(v, w)` theo
m/s và rad/s; `max_v > 0`, `max_w >= 0` là giới hạn vận tốc, không phải duty.

Theo [deployment GNM gốc](https://github.com/robodhruv/drive-any-robot/blob/main/deployment/src/navigate.py),
hàm tự scale `x, y` bằng `max_v / frame_rate` đúng một lần, giữ heading,
rồi dùng công thức controller PlaceNav với `DT = 1 / frame_rate`.
Khi `x > 0` và không sát gốc, công thức tương đương
`v = raw_x * max_v`, `w = atan(raw_y / raw_x) * frame_rate` trước giới hạn.
Scale này tạo độ dài điều khiển cho robot đích, không đo khoảng cách thực
từ ảnh. `frame_rate` là nhịp điều khiển mục tiêu, không phải thời gian inference.

Sau khi có output tensor GNM `[1, 5, 4]`, cách gọi là:

```python
from navigation.pd_controller import waypoint_to_velocity

chosen = waypoints[0, 2].detach().cpu().numpy()  # waypoint thứ ba, chưa scale
v, w = waypoint_to_velocity(chosen, max_v=0.10, max_w=0.60, frame_rate=5.0)
print(v, w)
```

Các giới hạn trên chỉ minh họa, chưa được hiệu chỉnh trên JetBot.
Thử trực tiếp từ `robot/`, không nạp model hoặc mở phần cứng:

```sh
uv run --no-sync python src/navigation/pd_controller.py \
  --waypoint 0.9002965688705444 0.03915815055370331 0.99998939037323 -0.00460240850225091 \
  --max-v 0.10 --max-w 0.60
```

Kết quả: `v=0.090030 m/s, w=0.217337 rad/s`.

Hàm xử lý quay tại chỗ khi `x` gần 0; tại gốc, waypoint 2D trả vận tốc 0,
waypoint 4D dùng heading. Waypoint phía sau (`x < 0`) vẫn là đầu ra hợp lệ
của model: controller giới hạn `v` về 0, giữ công thức tính `w` và giới hạn
`max_w`, theo controller PlaceNav gốc; không phát lệnh lùi.
Dữ liệu sai shape, NaN/Inf, heading bằng vector 0 hoặc tham số không hợp lệ
gây `ValueError`.
Bên sở hữu motor phải bắt lỗi và dừng; hàm không tự dừng motor hoặc chạy watchdog.
Trước khi chạy thực tế cần nối qua `SafetyLayer.filter()` rồi `JetMotors.drive()`,
kiểm tra tuổi ảnh/waypoint và hiệu chỉnh motor.

Chạy kiểm tra độc lập, chỉ cần Python chuẩn:

```sh
uv run --no-sync python -m unittest discover -s tests -p 'test_pd_controller.py' -v
```

Source model/filter được tái sử dụng từ PlaceNav; giấy phép tại
[LICENSE.PlaceNav](../placenavigation/place_recognition/LICENSE.PlaceNav).

Kết quả kiểm tra model đã có trong [checklist](../../../checklist.md).
