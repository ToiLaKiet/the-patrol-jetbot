"""JetBot camera and inference viewer. Teach uses the existing joystick CLI."""
import argparse
import base64
import json
import math
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import ThreadingMixIn
import signal
import subprocess
import traceback
import sys
import threading
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "robot/src"))
import cv2


def jpeg(frame):
    ok, data = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
    if not ok:
        raise ValueError("Không mã hóa được ảnh")
    return data.tobytes()


ROBOT = ROOT / "robot"


class DriveSession:
    STARTUP_TIMEOUT = 10.0
    CONTROL_TIMEOUT = 1.5

    def __init__(self, args, settings):
        self.options = {}
        limits = dict(max_v=args.max_v, max_w=args.max_w, wheelbase=None,
                      v_full=None, min_posterior=1, max_duty=0.1)
        for key, limit in limits.items():
            value = settings.get(key)
            if (type(value) not in (float, int) or value < 0 or (value == 0 and key != "max_w")
                    or value > sys.float_info.max
                    or not math.isfinite(value) or (limit is not None and value > limit)):
                raise ValueError("Thông số tự hành không hợp lệ: " + key)
            self.options[key] = value
        self.token = secrets.token_hex(16)
        self.connected = threading.Event()
        self.phase = "waiting"
        self.challenge = None
        self.last_pulse = time.monotonic()
        self.deadline = self.last_pulse + self.STARTUP_TIMEOUT
        self.lock = threading.Lock()

    def heartbeat(self, token, reply=None):
        with self.lock:
            now = time.monotonic()
            if token != self.token or now >= self.deadline:
                raise ValueError("Phiên điều khiển hết hạn.")
            if self.phase == "confirming":
                if reply != self.challenge:
                    return self.challenge
                self.phase = "armed"
            if self.phase == "armed":
                self.deadline = now + self.CONTROL_TIMEOUT
            elif self.phase == "waiting":
                self.deadline = now + self.STARTUP_TIMEOUT
            self.last_pulse = now
            self.connected.set()

    def begin_loading(self):
        with self.lock:
            if not self.connected.is_set() or time.monotonic() >= self.deadline:
                raise RuntimeError("Chưa kết nối được với tab tự hành.")
            self.phase = "loading"
            self.deadline = math.inf
        print("Tự hành: đang nạp thư viện và model, motor chưa khởi tạo.", flush=True)

    def arm(self, stop):
        # A pulse queued during loading cannot acknowledge this new challenge.
        with self.lock:
            now = time.monotonic()
            gap = now - self.last_pulse
            self.phase = "confirming"
            self.challenge = secrets.token_hex(16)
            self.connected.clear()
            self.deadline = now + self.STARTUP_TIMEOUT
        print("Tự hành: đã nạp model, tín hiệu gần nhất cách {:.1f}s. Chờ tab xác nhận.".format(gap),
              flush=True)
        while not stop.is_set():
            self.check()
            if self.connected.wait(.05):
                self.check()
                return not stop.is_set()
        return False

    def check(self):
        with self.lock:
            if time.monotonic() >= self.deadline:
                if self.phase == "confirming":
                    raise RuntimeError("Tab chưa xác nhận sau khi nạp model. Tải lại dashboard và thử lại.")
                if self.phase != "armed":
                    raise RuntimeError("Chưa nhận được tín hiệu đầu tiên từ tab tự hành.")
                raise RuntimeError("Mất kết nối điều khiển. Đã hủy tự hành.")


class Workflow:
    def __init__(self, args):
        self.args = args
        self.default = args.topomap_dir
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.drive = None
        self.mode = "idle"
        self.message = ""
        self.runs = []
        self.routes = ["route_demo"] if args.demo else []

    def choices(self):
        if self.args.demo:
            return dict.fromkeys(self.runs), dict.fromkeys(self.routes)
        runs = {p.name: p for p in (ROBOT/"teach").glob("run_*")
                if not p.is_symlink() and (p/"samples.csv").is_file()}
        routes = {p.name: p for p in (ROBOT/"topomaps").glob("*")
                  if p.is_dir() and not p.is_symlink() and not p.name.startswith(".")}
        if self.default:
            routes[self.default.name] = self.default
        return runs, routes

    def status(self, server=None):
        with self.lock:
            runs, routes = self.choices()
            return dict(mode=self.mode, frame=bool(server and server.latest and self.mode in ("live", "drive", "goal")
                                                  and not self.ready.is_set()), demo=self.args.demo, message=self.message,
                        limits=None if self.args.demo else dict(max_v=self.args.max_v, max_w=self.args.max_w),
                        runs=sorted(runs, reverse=True), routes=sorted(routes),
                        selected=self.args.topomap_dir.name if self.args.topomap_dir else "")

    def command(self, action, name, data=None):
        data = data or {}
        with self.lock:
            if action == "heartbeat" and self.mode == "drive" and not self.stop.is_set():
                return self.drive.heartbeat(data.get("token"), data.get("reply"))
            if action == "stop" and self.mode in ("teach", "live", "drive", "goal"):
                self.stop.set()
                if self.mode == "goal":
                    self.mode = "idle"
                return
            if self.mode != "idle":
                raise ValueError("Đang có phiên hoạt động.")
            runs, routes = self.choices()
            if action == "map" and name in runs:
                self.source = runs[name]
                self.destination = ROBOT/"topomaps"/name
            elif action == "drive" and not self.args.demo and name in routes:
                self.drive = DriveSession(self.args, data)
                self.args.topomap_dir = routes[name]
            elif action == "live" and name in routes:
                self.args.topomap_dir = routes[name] or Path(name)
            elif action != "teach":
                raise ValueError("Chọn phiên hoặc tuyến hợp lệ.")
            self.message = ""
            self.mode = action
            self.stop.clear()
            self.ready.set()
            if action == "drive":
                return self.drive.token

    def execute(self, server):
        if self.mode == "teach":
            if self.args.demo:
                self.stop.wait()
                self.runs.insert(0, "run_demo_{:03}".format(len(self.runs)+1))
            else:
                with subprocess.Popen([sys.executable, "src/teach/record_route.py",
                                       "--l1-button", str(self.args.l1_button)],
                                      cwd=str(ROBOT), start_new_session=True) as proc:
                    try:
                        while proc.poll() is None and not self.stop.wait(.2):
                            pass
                    finally:
                        if proc.poll() is None:
                            proc.send_signal(signal.SIGINT)
                        code = proc.wait()
                    if code not in (0, -signal.SIGINT, 130):
                        raise RuntimeError("Teach lỗi. Kiểm tra tay cầm và log JetBot.")
            return "Đã đóng Teach. Chọn phiên để tạo topomap."
        if self.mode == "map":
            if self.args.demo:
                if self.destination.name in self.routes:
                    raise ValueError("Tuyến đã tồn tại.")
                self.routes.append(self.destination.name)
            else:
                from teach.create_topomap import create_topomap
                create_topomap(self.source, self.destination, dt=2.0)
            self.args.topomap_dir = self.destination
            return "Đã tạo tuyến " + self.destination.name
        if self.mode == "drive":
            drive_route(server, self.args, self.drive)
        elif self.args.demo:
            demo(server)
        else:
            live(server, self.args)
        return ""

    def run(self, server):
        while True:
            self.ready.wait()
            with server.changed:
                server.latest = None
                self.ready.clear()
            try:
                message = self.execute(server)
            except Exception as error:
                traceback.print_exc()
                message = str(error) or "Không thể chạy phiên."
            with self.lock:
                self.message = message
                goal = self.mode in ("live", "drive") and not self.stop.is_set() and not message
                self.drive = None
                self.mode = "goal" if goal else "idle"
                if not goal:
                    server.latest = None


class Dashboard(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    latest = None
    maps = ()

    def __init__(self, address, demo_origin=None, log_file=None):
        self.changed = threading.Condition()
        self.demo_origin = demo_origin
        self.log_file = log_file
        super().__init__(address, Handler)

    def publish(self, frame, session=None, **data):
        data["image"] = base64.b64encode(jpeg(frame)).decode("ascii")
        data["count"] = len(self.maps)
        packet = ("data: " + json.dumps(data, allow_nan=False) + "\n\n").encode()
        with self.changed:
            if session is not None and self.flow.drive is not session:
                return
            self.latest = packet
            self.changed.notify_all()


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        if self.path not in ("/status", "/logs", "/heartbeat"):
            super().log_request(code, size)

    def is_local_host(self):
        # An SSH tunnel can use a different port on the browser's machine.
        hostname = self.headers.get("Host", "").partition(":")[0]
        return hostname in ("localhost", "127.0.0.1")

    def do_POST(self):
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if self.server.demo_origin:
            valid_origin = origin == self.server.demo_origin
        else:
            valid_origin = self.is_local_host() and origin == "http://" + host
        if (not valid_origin
                or self.headers.get("Content-Type") != "application/json"):
            return self.send_error(403)
        self.connection.settimeout(5)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024:
                raise ValueError("Lệnh không hợp lệ.")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not isinstance(data.get("name", ""), str):
                raise ValueError("Lệnh không hợp lệ.")
            token = self.server.flow.command(self.path[1:], data.get("name", ""), data)
        except ValueError as error:
            self.send_response(409)
            self.end_headers()
            self.wfile.write(str(error).encode())
            return
        if token:
            self.respond("application/json")
            key = "challenge" if self.path == "/heartbeat" else "token"
            self.wfile.write(json.dumps({key: token}).encode())
            return
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        self.connection.settimeout(5)
        if self.path == "/status":
            self.respond("application/json")
            status = self.server.flow.status(self.server)
            status["logs"] = self.server.log_file is not None
            self.wfile.write(json.dumps(status).encode())
        elif self.path == "/logs":
            if self.server.log_file is None:
                return self.send_error(404)
            if not self.is_local_host():
                return self.send_error(403)
            try:
                with self.server.log_file.open("rb") as log:
                    end = log.seek(0, 2)
                    start = max(0, end - 32768)
                    log.seek(start)
                    recent = log.read(end - start)
            except OSError:
                return self.send_error(503, "Log unavailable")
            if start and b"\n" in recent:
                recent = recent.split(b"\n", 1)[1]
            self.respond("text/plain; charset=utf-8")
            self.wfile.write(recent)
        elif self.path == "/events":
            self.respond("text/event-stream")
            last = None
            try:
                while True:
                    with self.server.changed:
                        self.server.changed.wait_for(lambda: self.server.latest is not last, 5)
                        current = self.server.latest
                    if current is None and last is not None:
                        return
                    self.wfile.write(current if current is not last else b": ping\n\n")
                    last = current
            except OSError:
                return
        elif self.path == "/":
            self.respond("text/html; charset=utf-8")
            self.wfile.write((ROOT / "app/frontend/index.html").read_bytes())
        elif self.path.startswith("/map/") and self.path[5:].isdigit() and len(self.path) < 15:
            index = int(self.path[5:])
            if index >= len(self.server.maps):
                return self.send_error(404)
            self.respond("image/jpeg")
            self.wfile.write(self.server.maps[index])
        else:
            self.send_error(404)

    def respond(self, content):
        self.send_response(200)
        self.send_header("Content-Type", content)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()


def load_navigation(server, args):
    from navigation.images import read_frame
    from navigation.main import build_stack

    localizer, planner, controller = build_stack(args)
    server.maps = [jpeg(cv2.resize(read_frame(p), (128, 128))) for p in localizer.map_paths]
    return localizer, planner, controller


def prediction(result, scale):
    points = result["waypoints"]
    return dict(node=result["node"], subgoal=result["subgoal"], posterior=result["posterior"],
                goal=result["reached_goal"], points=[] if points is None else points[:, :2].tolist(),
                gnm=result["timings_ms"]["planner"], v=result["v"], w=result["w"],
                scale=scale, stamp=result["timestamp"])


def drive_route(server, args, session):
    def should_stop():
        if server.flow.stop.is_set():
            return True
        session.check()
        return False

    while not session.connected.wait(.05):
        if should_stop():
            return
    if server.flow.stop.is_set():
        return
    session.begin_loading()
    from hardware.patroljet import PatrolJet
    from humandetector.human_detector import HumanDetector
    from navigation.images import read_frame
    from safety.safety import SafetyConfig, SafetyLayer

    options = session.options.copy()
    duty = options.pop("max_duty")
    scale = options["max_v"] / args.frame_rate

    def show_prediction(frame, result):
        # Runs in the inference worker, outside the motor supervision loop.
        if not server.flow.stop.is_set():
            server.publish(frame, session=session, drive=True, box=None, score=None, yolo=None,
                           **prediction(result, scale))

    if server.flow.stop.is_set():
        return
    localizer, planner, controller = load_navigation(server, args)
    if server.flow.stop.is_set():
        return
    detector = HumanDetector()
    if server.flow.stop.is_set():
        return
    started = time.monotonic()
    detector.detect(read_frame(localizer.map_paths[0]))
    print("Tự hành: chạy thử YOLO trên ảnh topomap mất {:.2f}s.".format(
        time.monotonic() - started), flush=True)
    if server.flow.stop.is_set() or not session.arm(server.flow.stop):
        return
    robot = PatrolJet("Patrol-01", max_duty=duty)
    try:
        robot.safety = SafetyLayer(SafetyConfig(v_max=options["max_v"], w_max=options["max_w"]))
        robot.run_navigation(localizer, planner, controller=controller, frame_rate=args.frame_rate,
                             human_detector=detector, should_stop=should_stop,
                             on_prediction=show_prediction, **options)
    finally:
        robot.close()


def live(server, args):
    from hardware.camera import JetCamera
    from humandetector.human_detector import HumanDetector
    from navigation.live.workers import observations
    from navigation.navigate import navigate

    localizer, planner, controller = load_navigation(server, args)
    detector = HumanDetector()
    camera = JetCamera()
    sample = {}

    def frames():
        for stamp, frame in observations(camera, server.flow.stop, args.frame_rate, 1, planner.context_size):
            start = time.monotonic()
            _, box, score = detector.detect(frame)
            sample.update(frame=frame, box=box, score=score, yolo=(time.monotonic()-start)*1000)
            yield stamp, frame

    try:
        if server.flow.stop.is_set():
            return
        camera.start()
        for result in navigate(frames(), localizer, planner, args.max_v, args.max_w,
                               args.frame_rate, controller=controller):
            server.publish(**sample, **prediction(result, args.max_v / args.frame_rate))
    finally:
        camera.stop()


def demo(server):
    import numpy as np

    def scene(x):
        frame = np.full((400, 640, 3), (149, 145, 135), np.uint8)
        for side in (0, 640):
            for y in (0, 400):
                cv2.line(frame, (side, y), (320, 185), (95, 94, 87), 2)
        for i in range(5):
            d = int(310 * .68**i)
            cv2.rectangle(frame, (320-d, 185-d//2), (320+d, 185+d//2), (174, 170, 158), 3)
            cv2.rectangle(frame, (320-d//4, 185-d//2), (320+d//4, 181-d//3), (225, 236, 236), -1)
        if x:
            cv2.circle(frame, (x, 127), 19, (58, 54, 44), -1)
            cv2.rectangle(frame, (x-29, 149), (x+29, 234), (81, 69, 45), -1)
            for sign in (-1, 1):
                cv2.line(frame, (x+sign*13, 235), (x+sign*19, 310), (49, 44, 38), 18)
        return frame

    server.maps = [jpeg(cv2.resize(scene(120+i*35), (128, 80))) for i in range(12)]
    while not server.flow.stop.is_set():
        t = time.monotonic()
        x = int(206+80*math.sin(t*.6)) if t % 12 < 10 else 0
        node = 2 + int(t/5) % 7
        server.publish(scene(x), demo=True, stamp=t, node=node, subgoal=node+1, posterior=.942,
                       box=[x-32, 104, x+32, 322] if x else None, score=.962 if x else None,
                       points=[[i, -.065*i*i*math.sin(t*.7)] for i in range(1, 6)],
                       scale=.08, yolo=32, gnm=86, v=.24, w=.12*math.sin(t*.7))
        time.sleep(.1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--l1-button", type=int, default=4)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--topomap-dir", type=Path)
    parser.add_argument("--max-v", type=float)
    parser.add_argument("--max-w", type=float)
    parser.add_argument("--frame-rate", type=float, default=5)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--demo-origin", help="URL HTTPS công khai của demo, không có đường dẫn.")
    parser.add_argument("--log-file", type=Path, help="File log của app JetBot để hiển thị trên dashboard.")
    models = ROOT / "robot/checkpoints"
    parser.set_defaults(stack="placenav", live=False, navigate=True, device="cuda",
                        checkpoint=models/"efficientnet_85x85.pth", gnm_checkpoint=models/"gnm_large.pth")
    args = parser.parse_args()
    if args.demo and args.log_file is not None:
        parser.error("--log-file chỉ dùng khi kết nối JetBot thật")
    if args.demo_origin is not None:
        if not args.demo:
            parser.error("--demo-origin cần --demo")
        try:
            origin = urlsplit(args.demo_origin)
            valid_origin = (origin.hostname and origin.netloc == origin.hostname
                            and args.demo_origin == "https://" + origin.netloc)
        except ValueError:
            valid_origin = False
        if not valid_origin:
            parser.error("--demo-origin cần URL dạng https://demo.example.com")
    if not args.demo and (args.max_v is None or args.max_w is None):
        parser.error("Cần --max-v và --max-w như cấu hình navigation")
    if not args.demo and (not all(math.isfinite(v) for v in (args.max_v, args.max_w, args.frame_rate))
                          or args.max_v <= 0 or args.max_w < 0 or args.frame_rate <= 0):
        parser.error("Cần max-v, frame-rate > 0 và max-w >= 0 hữu hạn.")
    host = "0.0.0.0" if args.demo_origin else "127.0.0.1"
    with Dashboard((host, args.port), args.demo_origin, args.log_file) as server:
        print(args.demo_origin or "http://127.0.0.1:{}".format(server.server_port), flush=True)
        server.flow = Workflow(args)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            server.flow.run(server)
        except KeyboardInterrupt:
            pass
