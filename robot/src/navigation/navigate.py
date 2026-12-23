# Luồng xử lý:
# Chuỗi (timestamp, ảnh BGR) → localizer trả posterior → chọn node/subgoal.
# Planner nhận context và ảnh subgoal → waypoint → controller tính (v, w).
# Dùng chung cho replay và live; hàm này không mở camera hoặc gửi lệnh motor.

"""Topological navigation: ordered BGR observations -> waypoints -> (v, w).

Adapted from PlaceNav (MIT; see ../placenavigation/place_recognition/LICENSE.PlaceNav).
"""

from collections import deque
import logging
import math
from numbers import Integral, Real
import time

import numpy as np

from .images import read_frame
from .localizer import validate_posterior


# Duy trì context ảnh theo thời gian, tính quyết định điều hướng và yield từng kết quả cho bên gọi.
def navigate(observations, localizer, planner, max_v, max_w, frame_rate=5.0,
             goal_node_idx=-1, lookahead=1, target_waypoint_idx=2, max_context_gap=None, *,
             controller, on_prediction=None):
    """Yield navigation results from (timestamp_seconds, BGR_frame) observations.

    Create the localizer and planner once per session. Timestamps must be
    finite and increase; duplicates are skipped. The planner specifies the required context length.
    Frames must already be sampled at the desired cadence. No camera or motor
    is opened here, and timestamps are not compared to a live clock.
    max_context_gap discards the context after a gap and rebuilds it from new
    frames; the live motor owner independently enforces command freshness.
    Goal detection follows PlaceNav's node equality and yields zero velocities.
    Errors propagate; any future motor caller must stop on errors and exit.
    """
    controller([0, 0], max_v, max_w, frame_rate)
    if max_context_gap is not None and (not isinstance(max_context_gap, Real)
                                       or not math.isfinite(max_context_gap) or max_context_gap <= 0):
        raise ValueError("max_context_gap phải hữu hạn và > 0.")
    
    map_size = len(localizer.map_paths)
    
    if map_size == 0 or not isinstance(goal_node_idx, Integral) or not -1 <= goal_node_idx < map_size:
        raise ValueError("Goal index không hợp lệ hoặc topomap rỗng.")
    goal_node_idx = map_size - 1 if goal_node_idx == -1 else goal_node_idx
    
    if not isinstance(lookahead, Integral) or lookahead < 1:
        raise ValueError("lookahead phải là số nguyên >= 1.")
    if (not isinstance(target_waypoint_idx, Integral)
            or not 0 <= target_waypoint_idx < planner.num_waypoints):
        raise ValueError("Chỉ số waypoint không hợp lệ.")

    if not isinstance(planner.context_size, Integral) or planner.context_size < 0:
        raise ValueError("context_size phải là số nguyên không âm.")
    
    topomap = [planner.prepare_frame(read_frame(path)) for path in localizer.map_paths]
    context = deque(maxlen=planner.context_size + 1)
    last_timestamp = None
    
    for timestamp, frame in observations:
        started = time.perf_counter()
        if not isinstance(timestamp, Real) or not math.isfinite(timestamp):
            raise ValueError("Timestamp phải hữu hạn.")
        if last_timestamp is not None:
            if timestamp < last_timestamp:
                raise ValueError("Ảnh phải theo thứ tự timestamp tăng dần.")
            if timestamp == last_timestamp:
                continue
            if max_context_gap is not None and timestamp - last_timestamp > max_context_gap:
                context.clear()
        # The live caller checks capture age against the monotonic clock.
        context.append(planner.prepare_frame(frame))
        last_timestamp = timestamp
        if len(context) < context.maxlen:
            continue

        timings = {"preprocess": (time.perf_counter() - started) * 1000,
                   "localize": 0.0, "planner": 0.0, "controller": 0.0}
        stage_started = time.perf_counter()
        posteriors = validate_posterior(localizer.localize(frame), map_size)
        node = int(np.argmax(posteriors))
        posterior = float(posteriors[node])
        timings["localize"] = (time.perf_counter() - stage_started) * 1000
        subgoal = min(node + lookahead, goal_node_idx)
        reached_goal = node == goal_node_idx
        waypoints = chosen = None
        v, w = 0.0, 0.0
        if not reached_goal:
            stage_started = time.perf_counter()
            waypoints = np.asarray(planner.predict(list(context), topomap[subgoal]))
            if (waypoints.ndim != 2 or waypoints.shape[0] != planner.num_waypoints
                    or waypoints.shape[1] not in (2, 4) or not np.isfinite(waypoints).all()):
                raise ValueError("Planner phải trả waypoint [K,2] hoặc [K,4] hữu hạn.")
            timings["planner"] = (time.perf_counter() - stage_started) * 1000
            stage_started = time.perf_counter()
            chosen = waypoints[target_waypoint_idx]
            v, w = controller(chosen, max_v, max_w, frame_rate)
            timings["controller"] = (time.perf_counter() - stage_started) * 1000

        logging.getLogger(__name__).info(
            "timestamp=%.6f node=%d posterior=%.4f subgoal=%d waypoint=%s v=%.4f w=%.4f goal=%s timings_ms=%s",
            timestamp, node, posterior, subgoal, chosen, v, w, reached_goal, timings,
        )
        result = {
            "timestamp": timestamp, "node": node, "posterior": posterior,
            "posteriors": posteriors, "subgoal": subgoal, "waypoints": waypoints,
            "chosen_waypoint": chosen, "v": v, "w": w, "reached_goal": reached_goal,
            "time_ms": (time.perf_counter() - started) * 1000,
            "timings_ms": {name: round(value, 1) for name, value in timings.items()},
        }
        if on_prediction is not None:
            on_prediction(frame, result)
        yield result
        if reached_goal:
            return

    if len(context) < context.maxlen:
        raise ValueError("Cần ít nhất {} ảnh mới để tạo context planner.".format(context.maxlen))
