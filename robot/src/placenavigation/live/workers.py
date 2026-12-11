"""Camera sampling and inference workers. These functions never command motors."""

from queue import Empty, Full
import time


def publish(queue, item, stopped):
    """Wait for queue capacity, but allow session shutdown to cancel the write."""
    while not stopped.is_set():
        try:
            queue.put(item, timeout=0.02)
            return
        except Full:
            pass


def _wait_for_camera(camera_ready, stopped):
    while not camera_ready.wait(0.02):
        if stopped.is_set():
            return False
    return not stopped.is_set()


def _warmup_models(localizer, model):
    """Initialize both forward paths without updating the localization belief."""
    import torch

    from utils import preprocess_frame
    from ..inference import read_frame

    frame = read_frame(localizer.map_paths[0])
    localizer.extractor(frame)
    device = next(model.parameters()).device
    goal = preprocess_frame(frame).unsqueeze(0).to(device)
    context = goal.repeat(1, model.context_size + 1, 1, 1)
    with torch.no_grad():
        distance, waypoints = model(context, goal)
        if not torch.isfinite(distance).all().item() or not torch.isfinite(waypoints).all().item():
            raise ValueError("Warm-up GNM trả NaN/Inf.")


def observations(camera, stopped, frame_rate, command_timeout, context_size):
    """Sample fresh camera frames at the navigation cadence."""
    last_timestamp = None
    next_sample = time.monotonic()
    while not stopped.is_set():
        if stopped.wait(max(0.0, next_sample - time.monotonic())):
            return
        observation = camera.get_observation()
        if observation is None or observation[0] == last_timestamp:
            stopped.wait(0.01)
            continue
        timestamp, frame = observation
        if time.monotonic() - timestamp > command_timeout:
            raise RuntimeError("CAMERA_LOST: ảnh camera quá hạn.")
        if last_timestamp is not None and timestamp - last_timestamp > command_timeout:
            print("LIVE: khoảng cách ảnh {:.2f}s; bỏ context cũ, gom lại {} ảnh mới.".format(
                timestamp - last_timestamp, context_size + 1), flush=True)
        last_timestamp = timestamp
        next_sample = time.monotonic() + 1.0 / frame_rate
        yield timestamp, frame


def navigation_worker(camera, localizer, model, options, results,
                      stopped, warmed_up, camera_ready):
    try:
        from ..navigate import navigate

        started = time.monotonic()
        print("LIVE: warm-up CosPlace + GNM; motor đang dừng.", flush=True)
        _warmup_models(localizer, model)
        if stopped.is_set():
            return
        print("LIVE: warm-up xong sau {:.2f}s; chờ mở camera.".format(
            time.monotonic() - started), flush=True)
        warmed_up.set()
        if not _wait_for_camera(camera_ready, stopped):
            return
        print("LIVE: gom {} ảnh camera mới.".format(model.context_size + 1), flush=True)
        frames = observations(camera, stopped, options['frame_rate'],
                              options['max_context_gap'], model.context_size)
        for result in navigate(frames, localizer, model, **options):
            print("node={node} posterior={posterior:.4f} subgoal={subgoal} "
                  "v={v:.4f} w={w:.4f} goal={reached_goal} time_ms={time_ms:.1f} timings_ms={}".format(
                      result.get("timings_ms", {}), **result), flush=True)
            publish(results, result, stopped)
        publish(results, None, stopped)
    except BaseException as error:
        publish(results, error, stopped)


def human_worker(camera, detector, results, stopped, camera_ready, frame_rate, command_timeout):
    try:
        if not _wait_for_camera(camera_ready, stopped):
            return
        last_timestamp = None
        while not stopped.is_set():
            observation = camera.get_observation()
            if observation is None or observation[0] == last_timestamp:
                stopped.wait(0.01)
                continue
            timestamp, frame = observation
            if not 0 <= time.monotonic() - timestamp <= command_timeout:
                raise RuntimeError("Ảnh detector quá hạn hoặc timestamp không hợp lệ.")
            last_timestamp = timestamp
            started = time.perf_counter()
            found, box, confidence = detector.detect(frame)
            publish(results, {
                "timestamp": timestamp, "found": bool(found), "box": box,
                "confidence": confidence, "time_ms": (time.perf_counter() - started) * 1000,
            }, stopped)
            stopped.wait(1.0 / frame_rate)
    except BaseException as error:
        failure = RuntimeError("HUMAN_DETECTOR_ERROR: " + str(error))
        failure.__cause__ = error
        publish(results, failure, stopped)


def report_human_result(results, command_timeout):
    """Report detection output only; this path never changes navigation state."""
    try:
        detection = results.get_nowait()
    except Empty:
        return
    if isinstance(detection, BaseException):
        print(str(detection), flush=True)
    elif (detection["found"] and
          0 <= time.monotonic() - detection["timestamp"] <= command_timeout):
        print("HUMAN: timestamp={:.6f} box={} confidence={} time_ms={:.1f}".format(
            detection["timestamp"], detection["box"], detection["confidence"],
            detection["time_ms"]), flush=True)
