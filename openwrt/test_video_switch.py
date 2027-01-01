import contextlib
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "runtime"))
import services


class VideoSwitchTest(unittest.TestCase):
    def test_sustained_low_speed_excludes_bursts_and_allows_cooldown(self):
        first = services.video_observation({}, [0.4, 0.5, 0.6, 0.7], 400)
        slow = services.video_observation(first, [0.3, 0.4, 0.5, 0.6], 460)
        self.assertIsNone(services.video_stall_rate({}, first, 410))
        self.assertEqual(services.video_stall_rate({}, slow, 470), 0.6)
        self.assertIsNone(services.video_stall_rate({"last_speed_switch": 350}, slow, 470))
        self.assertIsNone(services.video_stall_rate({}, slow, 560))
        for rates in ([0, 0, 0, 0.3], [0.4, 0.5, 0.6, 3]):
            self.assertEqual(services.video_observation(first, rates, 460)["slow_windows"], 0)

    def test_stalled_video_promotes_only_a_dual_verified_faster_alternative(self):
        now = int(time.time())
        names = ["current", "fast-but-no-google", "dual-pass"]
        group = {"now": "current", "all": names}
        rows = dict.fromkeys(names, (0, 0, ""))
        hot = {"YouTube": {"chosen": names, "stats": {
            "current": {"mbps": 1, "ttfb": 1, "google_checked": now, "failed": False},
        }}}
        ports = dict(zip(names, (301, 302, 303)))
        inputs = {"catalog.json": rows, "hot.json": hot, "traffic.json": {}}
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(services, "load", side_effect=lambda path: inputs[path.name]),
            patch.object(services, "search", return_value=names),
            patch.object(services, "ruby", return_value=b"1 1 1\n2 2 2\n3 3 3\n"),
            patch.object(services, "video_sample_url", return_value="https://www.youtube.com/sample"),
            patch.object(services, "endpoints", return_value=contextlib.nullcontext(ports)),
            patch.object(services, "video_start", side_effect=lambda port, _: ({302: 8, 303: 3}[port], 1)),
            patch.object(services, "video_sample", side_effect=lambda port, *_: ({302: 8, 303: 3}[port], 1)),
            patch.object(services, "google_check", side_effect=lambda port: 1 if port == 303 else None),
            patch.object(services, "commit") as publish,
        ):
            services.refill(None, "YouTube", group, names, Path(temp), slow_rate=0.6)
        args = publish.call_args.args
        self.assertEqual(args[4], ["dual-pass", "current"])
        self.assertEqual(args[6], (group, "dual-pass"))
        self.assertGreater(args[3]["stats"]["dual-pass"]["google_checked"], 0)
        self.assertTrue(args[3]["stats"]["fast-but-no-google"]["failed"])

    def test_switch_reconnects_only_video_media_on_the_old_line(self):
        def connection(key, host, leaf):
            return {"id": key, "metadata": {"host": host},
                    "chains": [leaf, services.VIDEO_AUTO, "YouTube"]}

        group = {"now": "new", "fixed": "old", "all": ["new", "old"]}
        closed = []

        def api(path, method="GET", body=None):
            if path == "/proxies/YouTube":
                return {"now": services.VIDEO_AUTO}
            if path == services.pool_path("YouTube"):
                if method == "DELETE":
                    group["fixed"] = ""
                return group
            if path == "/connections":
                return {"connections": [
                    connection("old-video", "segment.googlevideo.com", "old"),
                    connection("new-video", "segment.googlevideo.com", "new"),
                    connection("old-google", "www.google.com", "old"),
                ]}
            if method == "DELETE":
                closed.append(path)

        with (
            patch.object(services, "health", return_value=(group, ["new"])),
            patch.object(services.subprocess, "run"),
        ):
            self.assertTrue(services.activate_video_replacement(api, {"now": "old", "fixed": "old"}, "new"))
        self.assertEqual(closed, ["/connections/old-video"])


if __name__ == "__main__":
    unittest.main()
