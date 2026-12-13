"""End-to-end thin-line shimmer, scroll speed and auto text box tests for motion-critique's broadcast_check.py.

Run: python3 -I tests/test_broadcast_check_motion.py (standard library only, temp files only, no network).

End-to-end tests make small synthetic clips with ffmpeg (the script's only dependency) and check
each rule fails on a known positive and passes on a known negative. Split from
test_broadcast_check.py so each file stays under the 120 s budget in tools/run_tests.py."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.normpath(os.path.join(HERE, "..", "skills", "motion-critique", "scripts", "broadcast_check.py"))
spec = importlib.util.spec_from_file_location("broadcast_check", SCRIPT)
bc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bc)
HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@unittest.skipUnless(HAVE_FFMPEG, "ffmpeg not on PATH")
class MotionAndAutoBoxes(unittest.TestCase):
    """Thin-line shimmer, scroll speed and auto text boxes, on synthetic lossless clips."""
    W, H, FPS, N = 384, 216, 30, 120

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="bcheck-motion-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def raw_clip(self, name, frame_fn):
        """Encode gray frames from frame_fn(k) -> bytearray(W*H) losslessly (FFV1)."""
        out = os.path.join(self.dir, name + ".mkv")
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                              "-s", f"{self.W}x{self.H}", "-r", str(self.FPS), "-i", "-",
                              "-c:v", "ffv1", out], stdin=subprocess.PIPE)
        for k in range(self.N):
            p.stdin.write(bytes(frame_fn(k)))
        p.stdin.close()
        self.assertEqual(p.wait(), 0)
        return out

    def lines_frame(self, k, speed):
        """Twelve 1 px bright vertical lines, anti-aliased at x = x0 + speed * k."""
        f = bytearray(self.W * self.H)
        for i in range(12):
            x = 40 + 25 * i + speed * k
            x0, frac = int(x), x - int(x)
            for y in range(20, 150):
                f[y * self.W + x0] = round(200 * (1 - frac)) + 10
                f[y * self.W + x0 + 1] = round(200 * frac) + 10
        return f

    def run_check(self, path):
        p = subprocess.run([sys.executable, "-I", SCRIPT, path], capture_output=True, text=True, timeout=300)
        return p.returncode, p.stdout + p.stderr

    def line(self, out, label):
        return next(l.strip() for l in out.splitlines() if l.strip().startswith(label + ":"))

    def test_subpixel_move_shimmers_still_lines_pass(self):
        rc, out = self.run_check(self.raw_clip("slow", lambda k: self.lines_frame(k, 0.2)))
        self.assertTrue(self.line(out, "Thin-line shimmer").startswith("Thin-line shimmer: fail"), out)
        self.assertEqual(rc, 1)
        rc, out = self.run_check(self.raw_clip("still", lambda k: self.lines_frame(k, 0.0)))
        self.assertTrue(self.line(out, "Thin-line shimmer").startswith("Thin-line shimmer: pass"), out)

    def test_whole_pixel_move_does_not_shimmer(self):
        rc, out = self.run_check(self.raw_clip("whole", lambda k: self.lines_frame(k, 1.0)))
        self.assertTrue(self.line(out, "Thin-line shimmer").startswith("Thin-line shimmer: pass"), out)

    def crawl_frame(self, k, speed):
        """A band of thin strokes across the full width at rows 170-185, scrolling left."""
        f = bytearray(self.W * self.H)
        for x in range(self.W):
            u = (x + speed * k) % 12
            v = max(0.0, 1 - abs(u - 3))      # a 2 px stroke every 12 px, anti-aliased
            for y in range(170, 186):
                f[y * self.W + x] = round(230 * v)
        return f

    def test_scroll_speed_fractional_and_whole(self):
        rc, out = self.run_check(self.raw_clip("crawl15", lambda k: self.crawl_frame(k, 1.5)))
        sp = self.line(out, "Scroll speed")
        self.assertIn("fractional", sp, out)
        self.assertIn("1 px/frame", sp)
        self.assertIn("2 px/frame", sp)
        rc, out = self.run_check(self.raw_clip("crawl2", lambda k: self.crawl_frame(k, 2.0)))
        self.assertIn("whole-pixel", self.line(out, "Scroll speed"), out)

    def test_auto_boxes_find_white_type_and_crawl(self):
        def frame(k):
            f = bytearray(self.W * self.H)
            for y in range(60, 80):                      # a "title" block, inside title safe
                for x in range(120, 260):
                    f[y * self.W + x] = 255
            for y in range(188, 196):                    # a crawl edge to edge, rows 188-195
                for x in range(self.W):
                    f[y * self.W + x] = 255 if (x // 4) % 2 else 0
            return f
        rc, out = self.run_check(self.raw_clip("auto", frame))
        sa = self.line(out, "Safe areas")
        # title safe at 216 px tall ends at 205.2; the crawl ends at row 195
        self.assertTrue(sa.startswith("Safe areas: pass 2 text band(s)"), out)
        self.assertIn("lowest text ends at row 195", sa)
        self.assertIn("crawl at rows 188-195", sa)

    def test_auto_boxes_fail_past_title_safe(self):
        def frame(k):
            f = bytearray(self.W * self.H)
            for y in range(100, 120):
                for x in range(4, 100):                  # starts 4 px from the left edge: title safe is 19.2 px in
                    f[y * self.W + x] = 255
            return f
        rc, out = self.run_check(self.raw_clip("autofail", frame))
        self.assertTrue(self.line(out, "Safe areas").startswith("Safe areas: fail rows 100-119 past title safe by left"), out)
        self.assertEqual(rc, 1)

if __name__ == "__main__":
    unittest.main()
