"""Exercise the live path without Jetson hardware or a listening socket."""
import argparse
import base64
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import main
import numpy as np
from navigation import images
from navigation.main import add_navigation_options
from navigation.pd_controller import waypoint_to_velocity


class ViewerTest(unittest.TestCase):
    def test_dashboard_forwards_robot_timeouts(self):
        parser = argparse.ArgumentParser()
        add_navigation_options(parser)
        args = parser.parse_args(["--command-timeout", "5", "--startup-timeout", "90"])
        args.max_v, args.max_w, args.frame_rate = .1, .6, 5
        settings = dict(max_v=.2, max_w=.8, wheelbase=.1, v_full=.5,
                        min_posterior=.6, max_duty=.1)
        session = main.DriveSession(settings)
        session.heartbeat(session.token)
        server = SimpleNamespace(flow=SimpleNamespace(stop=main.threading.Event()))
        robot = Mock()
        stack = (Mock(map_paths=["0.jpg"]), Mock(), waypoint_to_velocity)
        frame = np.zeros((32, 32, 3), np.uint8)
        with patch.dict("sys.modules", {"hardware.patroljet": SimpleNamespace(PatrolJet=Mock(return_value=robot))}), \
                patch("humandetector.human_detector.HumanDetector"), \
                patch.object(images, "read_frame", return_value=frame), \
                patch("navigation.main.build_stack", return_value=stack), \
                patch.object(session, "arm", return_value=True):
            main.drive_route(server, args, session)
        self.assertEqual(robot.safety.cfg.cmd_timeout, 5)
        self.assertEqual(robot.safety.cfg.v_max, .2)
        self.assertEqual(robot.safety.cfg.w_max, .8)
        self.assertEqual(args.max_v, .1)
        self.assertEqual(robot.run_navigation.call_args[1]["startup_timeout"], 90)
        robot.close.assert_called_once()

    def test_queued_heartbeat_cannot_start_motors(self):
        options = dict(max_v=.05, max_w=.4, wheelbase=.1, v_full=.5,
                       min_posterior=.6, max_duty=.1)
        with patch("main.time.monotonic", return_value=0) as clock:
            session = main.DriveSession(options)
            session.heartbeat(session.token)
            session.begin_loading()
            clock.return_value = 30

            def queued_pulse(timeout):
                session.heartbeat(session.token)
                clock.return_value = 40
                return False

            with patch.object(session.connected, "wait", side_effect=queued_pulse):
                with self.assertRaisesRegex(RuntimeError, "chưa xác nhận"):
                    session.arm(main.threading.Event())
            self.assertFalse(session.connected.is_set())

    def test_slow_start_requires_new_pulse_then_enforces_drive_timeout(self):
        options = dict(max_v=.05, max_w=.4, wheelbase=.1, v_full=.5,
                       min_posterior=.6, max_duty=.1)
        with patch("main.time.monotonic", return_value=0) as clock:
            session = main.DriveSession(options)
            session.heartbeat(session.token)
            session.begin_loading()
            clock.return_value = 35
            session.check()
            stop = main.threading.Event()

            def new_pulse(timeout):
                self.assertFalse(session.connected.is_set())
                challenge = session.heartbeat(session.token)
                self.assertFalse(session.connected.is_set())
                session.heartbeat(session.token, "stale")
                self.assertFalse(session.connected.is_set())
                session.heartbeat(session.token, challenge)
                return True

            with patch.object(session.connected, "wait", side_effect=new_pulse):
                self.assertTrue(session.arm(stop))
            clock.return_value = 36.49
            session.check()
            clock.return_value = 36.51
            with self.assertRaises(RuntimeError):
                session.check()
            with self.assertRaises(ValueError):
                session.heartbeat(session.token)

    def test_drive_requires_local_robot_and_valid_calibration(self):
        settings = dict(max_v=.05, max_w=.4, wheelbase=.1, v_full=.5,
                        min_posterior=.6, max_duty=.1)
        demo = main.Workflow(SimpleNamespace(demo=True, topomap_dir=None))
        with self.assertRaises(ValueError):
            demo.command("drive", "route_demo", settings)
        flow = main.Workflow(SimpleNamespace(demo=False, topomap_dir=main.Path("route"),
                                             max_v=.05, max_w=.4))
        for invalid in ({}, dict(settings, max_v=0), dict(settings, max_w=-1),
                        dict(settings, max_w=float("inf")), dict(settings, max_duty=.11),
                        dict(settings, wheelbase=float("nan")), dict(settings, min_posterior=0)):
            with self.assertRaises(ValueError):
                flow.command("drive", "route", invalid)
            self.assertEqual(flow.mode, "idle")
        token = flow.command("drive", "route", settings)
        with self.assertRaises(ValueError):
            flow.command("heartbeat", "", {"token": "another tab"})
        self.assertFalse(flow.drive.connected.is_set())
        flow.command("heartbeat", "", {"token": token})
        self.assertTrue(flow.drive.connected.is_set())
        with patch("main.time.monotonic", return_value=flow.drive.deadline + .01):
            with self.assertRaises(ValueError):
                flow.command("heartbeat", "", {"token": token})
            with self.assertRaises(RuntimeError):
                flow.drive.check()
        flow.command("stop", "")
        self.assertTrue(flow.stop.is_set())

    def test_workflow(self):
        flow = main.Workflow(SimpleNamespace(demo=True, topomap_dir=None))
        with self.assertRaises(ValueError):
            flow.command("live", "../outside")
        flow.command("teach", "")
        with self.assertRaises(ValueError):
            flow.command("live", "route_demo")
        flow.command("stop", "")
        flow.execute(None)
        flow.mode = "idle"
        name = flow.status()["runs"][0]
        flow.command("map", name)
        flow.execute(None)
        flow.mode = "idle"
        flow.command("live", name)
        self.assertEqual(flow.status()["selected"], name)
        self.assertFalse(flow.stop.is_set())

    def test_frame_alignment_and_goal(self):
        camera = Mock()
        camera.get_observation.side_effect = lambda: (time.monotonic(), frame.copy())
        frame = np.zeros((32, 32, 3), np.uint8)
        detector = Mock()
        detector.detect.side_effect = [(True, (1, 2, 20, 30), .9), (False, None, None)]
        localizer = Mock(map_paths=["0.jpg", "1.jpg"])
        localizer.localize.side_effect = [[1, 0], [0, 1]]
        planner = Mock(context_size=0, num_waypoints=5)
        planner.predict.return_value = np.ones((5, 4), np.float32)
        parser = argparse.ArgumentParser()
        add_navigation_options(parser)
        args = parser.parse_args([])
        args.max_v, args.max_w, args.frame_rate = .2, 1, 100
        server = main.Dashboard.__new__(main.Dashboard)
        server.flow = SimpleNamespace(stop=main.threading.Event())
        server.changed = main.threading.Condition()
        packets = []

        def capture(**data):
            main.Dashboard.publish(server, **data)
            packets.append(json.loads(server.latest[6:]))

        server.publish = capture
        with patch.dict("sys.modules", {"hardware.camera": SimpleNamespace(JetCamera=lambda: camera)}), \
                patch("humandetector.human_detector.HumanDetector", return_value=detector), \
                patch.object(images, "read_frame", return_value=frame), \
                patch("navigation.main.build_stack", return_value=(localizer, planner, waypoint_to_velocity)):
            main.live(server, args)

        first, goal = packets
        self.assertEqual(first["box"], [1, 2, 20, 30])
        self.assertEqual(first["points"], [[1, 1]] * 5)
        self.assertTrue(base64.b64decode(first["image"]).startswith(b"\xff\xd8"))
        self.assertTrue(goal["goal"])
        self.assertIsNone(goal["box"])
        self.assertEqual(goal["points"], [])
        camera.stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
