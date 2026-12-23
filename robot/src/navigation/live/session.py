"""Coordinate two inference workers; supervise and command motors on the main loop."""

import math
from queue import Empty, Queue
import threading
import time

from .monitor import LiveState, apply_navigation_result, check_live_state, start_camera
from .workers import human_worker, navigation_worker, report_human_result


def _validate_config(max_v, max_w, frame_rate, wheelbase, v_full, min_posterior, startup_timeout, controller):
    controller([0, 0], max_v, max_w, frame_rate)
    if not all(math.isfinite(x) and x > 0 for x in (wheelbase, v_full)):
        raise ValueError("wheelbase và v_full phải hữu hạn và > 0.")
    if not math.isfinite(min_posterior) or not 0 < min_posterior <= 1:
        raise ValueError("min_posterior phải hữu hạn và trong (0, 1].")
    if not math.isfinite(startup_timeout) or startup_timeout <= 0:
        raise ValueError("startup_timeout phải hữu hạn và > 0.")


def run_live(camera, motors, safety, localizer, planner, max_v, max_w, wheelbase,
             v_full, min_posterior, frame_rate=5.0, goal_node_idx=-1,
             lookahead=1, target_waypoint_idx=2, startup_timeout=30.0, human_detector=None, *,
             controller, should_stop=None, on_prediction=None):
    """Stop on navigation failures/goal; human detection only reports boxes.

    Workers share shutdown/camera events, but publish to separate queues.
    Only this main loop runs supervision and motor commands. The caller owns
    camera cleanup; daemon workers may finish after the bounded shutdown wait.
    """
    motors.stop()
    _validate_config(max_v, max_w, frame_rate, wheelbase, v_full, min_posterior, startup_timeout, controller)
    stopped, warmed_up, camera_ready = threading.Event(), threading.Event(), threading.Event()
    navigation_results, human_results = Queue(maxsize=1), Queue(maxsize=1)
    options = dict(controller=controller, max_v=max_v, max_w=max_w, frame_rate=frame_rate,
                   goal_node_idx=goal_node_idx, lookahead=lookahead,
                   target_waypoint_idx=target_waypoint_idx, max_context_gap=safety.cfg.cmd_timeout)
    if on_prediction is not None:
        options["on_prediction"] = on_prediction
    workers = [threading.Thread(
        target=navigation_worker, name="navigation", daemon=True,
        args=(camera, localizer, planner, options, navigation_results,
              stopped, warmed_up, camera_ready),
    )]
    if human_detector is not None:
        workers.append(threading.Thread(
            target=human_worker, name="human-detector", daemon=True,
            args=(camera, human_detector, human_results, stopped, camera_ready,
                  frame_rate, safety.cfg.cmd_timeout),
        ))

    state = LiveState(first_result_deadline=time.monotonic() + startup_timeout)
    # shortcut: Python supervision cannot survive a process/driver stall; add a motor-side watchdog for that.
    try:
        for worker in workers:
            worker.start()
        while True:
            try:
                result = navigation_results.get(timeout=0.02)
            except Empty:
                result = None
            else:
                if isinstance(result, BaseException):
                    raise result
                if result is None:
                    if state.last_result is None:
                        raise RuntimeError("Navigation kết thúc trước waypoint hợp lệ đầu tiên: "
                                           + (state.startup_reason or "chưa có kết quả"))
                    return

            if should_stop is not None and should_stop():
                return
            if warmed_up.is_set() and not camera_ready.is_set():
                start_camera(camera, camera_ready, state, startup_timeout)
            
            # Mỗi vòng lặp luôn
            frame_time = check_live_state(camera, safety, state, camera_ready, startup_timeout)
            
            report_human_result(human_results, safety.cfg.cmd_timeout)
            if should_stop is not None and should_stop():
                return
            if apply_navigation_result(result, state, motors, safety, frame_time,
                                       min_posterior, wheelbase, v_full):
                return
    finally:
        stopped.set()
        motors.stop()
        for worker in workers:
            if worker.ident is not None:
                worker.join(timeout=0.2)
