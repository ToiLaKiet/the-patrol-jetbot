"""Software supervision and motor decisions, called only by the main loop."""

from dataclasses import dataclass
import time
from typing import Optional

from safety.safety import SafetyInput


@dataclass
class LiveState:
    first_result_deadline: float
    last_result: Optional[dict] = None
    startup_reason: Optional[str] = None
    last_check: Optional[float] = None


def start_camera(camera, camera_ready, state, startup_timeout):
    print("LIVE: mở camera sau warm-up; motor đang dừng.", flush=True)
    started = time.monotonic()
    camera.start()
    # Driver startup must not consume the first-frame/waypoint budget.
    state.last_check = time.monotonic()
    state.first_result_deadline = state.last_check + startup_timeout
    print("LIVE: camera mở sau {:.2f}s; chờ frame/waypoint đầu tối đa {:.1f}s.".format(
        time.monotonic() - started, startup_timeout), flush=True)
    camera_ready.set()


def check_live_state(camera, safety, state, camera_ready, startup_timeout):
    """Check camera and startup deadlines even when inference produces nothing."""
    frame_time = camera.last_frame_time
    now = time.monotonic()
    interval = now - state.last_check if state.last_check is not None else 0.0
    state.last_check = now
    if camera_ready.is_set():
        if frame_time is None and now > state.first_result_deadline:
            raise RuntimeError("CAMERA_LOST: chưa nhận callback frame đầu tiên sau khi mở camera.")
        if frame_time is not None and not 0 <= now - frame_time <= safety.cfg.cmd_timeout:
            phase = "chờ lệnh đầu" if state.last_result is None else "đã nhận lệnh"
            raise RuntimeError("CAMERA_LOST: tuổi frame {:.2f}s, giới hạn {:.2f}s. "
                               "Luồng camera {}, khoảng cách hai lần kiểm tra {:.2f}s, {}.".format(
                                   now - frame_time, safety.cfg.cmd_timeout,
                                   getattr(camera, "capture_status", "không rõ"), interval, phase))
    if state.last_result is None and now > state.first_result_deadline:
        raise RuntimeError("INFERENCE_TIMEOUT: chưa nhận được waypoint hợp lệ đầu tiên sau {:.1f}s "
                           "({}); lý do gần nhất: {}.".format(
                               startup_timeout, "map + context + inference"
                               if camera_ready.is_set() else "warm-up",
                               state.startup_reason or "chưa có kết quả"))
    return frame_time


def apply_navigation_result(result, state, motors, safety, frame_time,
                            min_posterior, wheelbase, v_full):
    """Recheck the last command every tick; send only new, valid commands.

    Return True when navigation reaches its goal. Startup rejects stale or
    uncertain waypoints while keeping motors stopped until a valid result.
    """
    candidate = result if result is not None else state.last_result
    if candidate is None:
        return False
    safety_input = SafetyInput(
        now=time.monotonic(), last_cmd_t=candidate["timestamp"],
        localized=candidate["posterior"] >= min_posterior,
        need_camera=True, camera_ok=frame_time is not None, battery=None,
    )
    # Check even zero commands so stale data cannot keep a session alive.
    reason = safety.check(safety_input)
    if reason != "OK":
        if state.last_result is None and reason in ("CMD_TIMEOUT", "LOCALIZATION_LOST"):
            motors.stop()
            state.startup_reason = reason
            print("LIVE: motor vẫn dừng; bỏ waypoint khởi động {} "
                  "(tuổi {:.3f}s, posterior {:.4f}); chờ kết quả hợp lệ.".format(
                      reason, safety_input.now - safety_input.last_cmd_t,
                      candidate["posterior"]), flush=True)
            return False
        raise RuntimeError("Dừng navigation: {} (tuổi waypoint {:.3f}s, giới hạn {:.3f}s; "
                           "posterior {:.4f}, ngưỡng {:.4f}).".format(
                               reason, safety_input.now - safety_input.last_cmd_t,
                               safety.cfg.cmd_timeout, candidate["posterior"], min_posterior))
    if result is None:
        return False
    v, w, reason = safety.filter(result["v"], result["w"], safety_input)
    if reason != "OK":
        raise RuntimeError("Dừng navigation: " + reason)
    state.last_result = result
    if result["reached_goal"] or (v == 0 and w == 0):
        motors.stop()
    else:
        motors.drive(v, w, wheelbase, v_full)
    return result["reached_goal"]
