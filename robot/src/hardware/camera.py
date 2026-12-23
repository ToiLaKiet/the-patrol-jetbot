import os
import re
import threading
import time

import cv2
from jetbot import Camera


def open_camera(width, height):
    mode = os.environ.get("JETBOT_SENSOR_MODE", "3")
    if mode == "3":
        return Camera.instance(width=width, height=height)
    if mode != "2":
        raise ValueError("JETBOT_SENSOR_MODE phải là 2 hoặc 3.")

    from jetbot.camera.opencv_gst_camera import OpenCvGstCamera

    class Mode2Camera(OpenCvGstCamera):
        # JetBot 0.4.3 hardcodes mode 3, including in its static instance() factory.
        def _gst_str(self):
            return (
                "nvarguscamerasrc sensor-id=0 sensor-mode=2 ! "
                "video/x-raw(memory:NVMM),width=1920,height=1080,format=NV12,framerate=30/1 ! "
                "nvvidconv ! video/x-raw,width={},height={},format=BGRx ! "
                "videoconvert ! video/x-raw,format=BGR ! appsink max-buffers=1 drop=true"
            ).format(self.width, self.height)

    return Mode2Camera(width=width, height=height)


class JetCamera:
    def __init__(self, width=224, height=224):
        self.width = width
        self.height = height
        self.camera = None
        self._lock = threading.Lock()
        self._observation = None

    def start(self):
        if self.camera is None:
            if not re.search(r"^\s*GStreamer:\s+YES\b", cv2.getBuildInformation(), re.MULTILINE):
                raise RuntimeError(
                    "OpenCV has no GStreamer support: {}. Remove pip OpenCV from .venv "
                    "and use JetPack system OpenCV via --system-site-packages; "
                    "see robot/README.md.".format(cv2.__file__)
                )
            self.camera = open_camera(self.width, self.height)
            self.camera.observe(self._on_frame, names="value")
            print("Camera: sensor-mode={}".format(os.environ.get("JETBOT_SENSOR_MODE", "3")), flush=True)

    @property
    def capture_status(self):
        thread = getattr(self.camera, "thread", None)
        if thread is None:
            return "không rõ"
        return "còn chạy" if thread.is_alive() else "đã thoát"

    def _on_frame(self, change):
        frame = change["new"]
        if frame is not None and frame.size:
            with self._lock:
                self._observation = (time.monotonic(), frame)

    @property
    def last_frame_time(self):
        with self._lock:
            return None if self._observation is None else self._observation[0]

    def get_observation(self):
        """Return (callback monotonic time, BGR copy), or None before a new frame."""
        if self.camera is None:
            raise RuntimeError("Camera not started")
        with self._lock:
            if self._observation is None:
                return None
            timestamp, frame = self._observation
            return timestamp, frame.copy()

    def get_frame(self):
        if self.camera is None:
            raise RuntimeError("Camera not started")

        frame = self.camera.value

        if frame is None or frame.size == 0:
            raise RuntimeError("Camera frame unavailable")

        return frame.copy()

    def stop(self):
        if self.camera is not None:
            try:
                self.camera.unobserve(self._on_frame, names="value")
            finally:
                try:
                    self.camera.stop()
                finally:
                    self.camera = None
                    with self._lock:
                        self._observation = None
