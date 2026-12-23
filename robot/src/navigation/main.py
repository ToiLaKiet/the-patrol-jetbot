# Luồng xử lý:
# Điểm vào CLI: tham số → nạp topomap/model → chọn chế độ định vị, replay hoặc live.
# Nhánh live gọi PatrolJet.run_navigation(); nhánh offline đọc ảnh và in kết quả.

"""Offline localization/navigation, or live camera -> safety -> motor Repeat."""

import argparse
import logging
import math
import os
from pathlib import Path
import platform
import sys
import time

if platform.machine() == "aarch64":
    os.environ.setdefault("OPENBLAS_CORETYPE", "ARMV8")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def positive_timeout(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("Timeout phải là số hữu hạn > 0.")
    return seconds


def add_navigation_options(parser):
    parser.add_argument("--goal-node-idx", type=int, default=-1, help="-1: node cuối topomap.")
    parser.add_argument("--lookahead", type=int, default=1)
    parser.add_argument("--target-waypoint-idx", type=int, default=2)
    parser.add_argument("--command-timeout", type=positive_timeout, default=1.0,
                        help="Tuổi ảnh/waypoint tối đa (giây, mặc định %(default)s).")
    parser.add_argument("--startup-timeout", type=positive_timeout, default=30.0,
                        help="Thời gian chờ warm-up và waypoint đầu sau khi mở camera (giây, mặc định %(default)s).")


# Đọc và kiểm tra tham số CLI, gọi run() và chuyển lỗi thành thông báo cho người chạy.
def main(argv=None):
    parser = argparse.ArgumentParser(description="PlaceNav: --query trên ảnh hoặc --live điều khiển motor.")
    parser.add_argument("--stack", choices=("placenav",), default="placenav",
                        help="Bộ localizer, planner và controller (mặc định: placenav).")
    parser.add_argument("--topomap-dir", type=Path, required=True,
                        help="Thư mục topomap chứa 0.jpg, 1.jpg, ...")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--query", type=Path,
                        help="Một ảnh hoặc thư mục ảnh tên số, không mở motor.")
    source.add_argument("--live", action="store_true", help="Camera trực tiếp → GNM → safety → motor.")
    parser.add_argument("--checkpoint", type=Path, default=Path("checkpoints/efficientnet_85x85.pth"))
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--navigate", action="store_true", help="Chạy thêm GNM và tính (v, w).")
    parser.add_argument("--gnm-checkpoint", type=Path, default=Path("checkpoints/gnm_large.pth"))
    parser.add_argument("--max-v", type=float, help="Giới hạn m/s, bắt buộc khi --navigate/--live.")
    parser.add_argument("--max-w", type=float, help="Giới hạn rad/s, bắt buộc khi --navigate/--live.")
    parser.add_argument("--frame-rate", type=float, default=5.0)
    add_navigation_options(parser)
    parser.add_argument("--wheelbase", type=float, help="Khoảng cách hai bánh (m), bắt buộc khi --live.")
    parser.add_argument("--v-full", type=float, help="Vận tốc bánh ước lượng ở duty=1 (m/s), bắt buộc khi --live.")
    parser.add_argument("--max-duty", type=float, default=0.1, help="Giới hạn duty khi --live (mặc định 0.1).")
    parser.add_argument("--min-posterior", type=float, help="Ngưỡng posterior đã thử trên tuyến, bắt buộc khi --live.")
    args = parser.parse_args(argv)
    if (args.navigate or args.live) and (args.max_v is None or args.max_w is None):
        parser.error("--navigate/--live cần --max-v và --max-w.")
    try:
        logging.basicConfig(filename="navigate.log", level=logging.INFO, format="%(asctime)s %(message)s")
        return run(args)
    except KeyboardInterrupt:
        print("Đã dừng navigation.", flush=True)
    except (OSError, ValueError, RuntimeError, ImportError) as error:
        parser.error(str(error))


def build_stack(args):
    """Select a matching localizer/planner/controller; query-only skips the planner."""
    if args.stack != "placenav":
        raise ValueError("Stack chưa được hỗ trợ: " + str(args.stack))
    from navigation.pd_controller import waypoint_to_velocity
    from placenavigation.inference import PlaceRecognition

    needs_planner = args.live or args.navigate
    if needs_planner:
        waypoint_to_velocity([0, 0], args.max_v, args.max_w, args.frame_rate)
    localizer = PlaceRecognition(args.topomap_dir, args.checkpoint, args.device)
    planner = None
    if needs_planner:
        from placenavigation.planner import GNMPlanner

        planner = GNMPlanner(args.gnm_checkpoint, args.device)
    return localizer, planner, waypoint_to_velocity


def run_motor_navigation(args, *, before_start=None, should_stop=None, on_prediction=None,
                         warmup_detector=False):
    """Shared motor session for the CLI and dashboard. Load models before arming."""
    for name in ("wheelbase", "v_full", "min_posterior"):
        if getattr(args, name) is None:
            raise ValueError("--live cần --" + name.replace("_", "-"))
    if (not all(math.isfinite(x) and x > 0 for x in (
            args.wheelbase, args.v_full, args.command_timeout, args.startup_timeout,
            args.max_duty, args.min_posterior))
            or args.max_duty > 1 or args.min_posterior > 1):
        raise ValueError("Hiệu chỉnh/timeout phải hữu hạn và > 0; duty/posterior <= 1.")

    from hardware.patroljet import PatrolJet
    from humandetector.human_detector import HumanDetector
    from navigation.images import read_frame
    from safety.safety import SafetyConfig, SafetyLayer

    safety = SafetyLayer(SafetyConfig(cmd_timeout=args.command_timeout,
                                      v_max=args.max_v, w_max=args.max_w))
    print("LIVE: command-timeout={}s, startup-timeout={}s".format(
        args.command_timeout, args.startup_timeout), flush=True)
    if should_stop and should_stop():
        return
    localizer, planner, controller = build_stack(args)
    if should_stop and should_stop():
        return
    detector = HumanDetector()
    if should_stop and should_stop():
        return
    if warmup_detector:
        started = time.monotonic()
        detector.detect(read_frame(localizer.map_paths[0]))
        print("LIVE: chạy thử YOLO trên ảnh topomap mất {:.2f}s.".format(
            time.monotonic() - started), flush=True)
    if before_start and not before_start(localizer.map_paths):
        return
    if should_stop and should_stop():
        return

    robot = PatrolJet("Patrol-01", max_duty=args.max_duty)
    try:
        robot.safety = safety
        print("LIVE: motor sẽ chạy sau khi đủ context và định vị đạt ngưỡng. Ctrl+C để dừng.", flush=True)
        robot.run_navigation(
            localizer, planner, controller=controller, max_v=args.max_v, max_w=args.max_w,
            wheelbase=args.wheelbase, v_full=args.v_full, min_posterior=args.min_posterior,
            frame_rate=args.frame_rate, goal_node_idx=args.goal_node_idx,
            lookahead=args.lookahead, target_waypoint_idx=args.target_waypoint_idx,
            startup_timeout=args.startup_timeout, human_detector=detector,
            should_stop=should_stop, on_prediction=on_prediction,
        )
    finally:
        robot.close()


# Khởi tạo tài nguyên theo chế độ: chỉ định vị, chạy GNM trên ảnh hoặc điều khiển robot thật.
def run(args):
    import numpy as np

    from navigation.images import image_paths, read_frame
    from navigation.localizer import validate_posterior

    if args.live:
        return run_motor_navigation(args)

    queries = image_paths(args.query) if args.query.is_dir() else [args.query]
    if not args.query.exists():
        raise ValueError("Không thấy ảnh query: " + str(args.query))
    localizer, planner, controller = build_stack(args)
    if args.navigate:
        from navigation.navigate import navigate

        if len(queries) < planner.context_size + 1:
            raise ValueError("--navigate cần ít nhất {} ảnh query theo thứ tự thời gian.".format(
                planner.context_size + 1))
        print("Khởi động các mô hình: Bayesian + GNM → (v, w); không mở camera/motor. Timestamp giả định theo --frame-rate.",
              flush=True)
        # shortcut: image-only replay assumes fixed cadence; use recorded timestamps for timing evaluation.
        observations = ((index / args.frame_rate, read_frame(path))
                        for index, path in enumerate(queries))
        for result in navigate(
                observations, localizer, planner, args.max_v, args.max_w, args.frame_rate,
                args.goal_node_idx, args.lookahead, args.target_waypoint_idx,
                controller=controller):
            chosen = result["chosen_waypoint"]
            print("t={timestamp:.3f} node={node} posterior={posterior:.4f} subgoal={subgoal} "
                  "v={v:.6f} w={w:.6f} goal={reached_goal} time_ms={time_ms:.1f} "
                  "timings_ms={timings_ms} waypoint={}".format(
                      None if chosen is None else chosen.tolist(), **result), flush=True)
        return

    # Hiển thị posterior trên ảnh query, không mở motor.
    print("Đã nạp {} node. Chỉ định vị trên ảnh; chưa điều khiển motor.".format(len(localizer.map_paths)), flush=True)
    for path in queries:
        frame = read_frame(path)
        started = time.perf_counter()
        posteriors = validate_posterior(localizer.localize(frame), len(localizer.map_paths))
        node = int(np.argmax(posteriors))
        probability = float(posteriors[node])
        elapsed_ms = (time.perf_counter() - started) * 1000
        print("{} -> node={} posterior={:.4f} time_ms={:.1f}".format(
            path.name, node, probability, elapsed_ms), flush=True)


if __name__ == "__main__":
    main()
