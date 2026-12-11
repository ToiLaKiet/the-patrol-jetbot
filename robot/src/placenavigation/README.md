# PlaceNav implementations

Thư mục này chứa model dùng cho stack `placenav` mặc định. Controller được chọn
cùng stack và đặt tại `navigation/pd_controller.py`:

| File | Vai trò |
| --- | --- |
| [inference.py](inference.py) | `PlaceRecognition`: CosPlace + Bayesian, triển khai `navigation.localizer.Localizer` |
| [planner.py](planner.py) | `GNMPlanner`, triển khai `navigation.planner.Planner` |
| [gnm.py](gnm.py) | Kiến trúc và loader checkpoint GNM |
| [navigation/pd_controller.py](../navigation/pd_controller.py) | Đổi waypoint normalized của GNM sang vận tốc `(v, w)` |
| [place_recognition/](place_recognition/) | CosPlace và bộ lọc Bayesian |

CLI, pipeline, giao diện localizer/planner và runtime live dùng chung nằm tại
[navigation/](../navigation/README.md). Chạy từ `robot/`:

```sh
uv run --no-sync python src/navigation/main.py --help
```

Khi thay model, truyền implementation localizer/planner và controller phù hợp
vào `navigation.navigate.navigate()` hoặc `navigation.live.run_live()`.
Giữ cặp `GNMPlanner` và `waypoint_to_velocity` khi dùng checkpoint GNM hiện tại.
