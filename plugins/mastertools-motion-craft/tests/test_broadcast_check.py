"""Known-answer tests for motion-critique's broadcast_check.py.

Run: python3 -I tests/test_broadcast_check.py (standard library only, temp files only, no network).

Pure-maths tests need nothing; the runaway-ffmpeg guards need ffmpeg. The end-to-end rule
tests live in test_broadcast_check_flash.py, test_broadcast_check_inputs.py and
test_broadcast_check_motion.py, so each file stays under the 120 s budget in tools/run_tests.py."""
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


class Maths(unittest.TestCase):
    def test_safe_margins_hd(self):
        # ST 2046-1: title safe 90% = 96 px / 54 px margins at 1920 x 1080; action 93%.
        for got, want in zip(bc.safe_box(1920, 1080, 0.90), (96.0, 54.0, 1824.0, 1026.0)):
            self.assertAlmostEqual(got, want, 6)
        x0, y0, x1, y1 = bc.safe_box(1920, 1080, 0.93)
        self.assertAlmostEqual(x1 - x0, 1785.6, 1)
        self.assertAlmostEqual(y1 - y0, 1004.4, 1)

    def test_box_over_edges(self):
        self.assertEqual(bc.box_vs_safe((100, 60, 1800, 1000), 1920, 1080, 0.90), {})
        self.assertEqual(bc.box_vs_safe((40, 60, 1800, 1000), 1920, 1080, 0.90), {"left": 56})
        self.assertEqual(bc.box_vs_safe((100, 60, 1900, 1070), 1920, 1080, 0.90), {"right": 76, "bottom": 44})

    def test_luminance_model(self):
        self.assertAlmostEqual(bc.nits(255, 255, 255), 200.0, 3)
        self.assertEqual(bc.nits(0, 0, 0), 0.0)
        self.assertLess(bc.nits(128, 128, 128), 50)          # gamma 2.4: mid code is ~44 cd/m2

    def test_red_value(self):
        v, sat = bc.red_value(255, 0, 0)
        self.assertTrue(sat)
        self.assertAlmostEqual(v, 320.0, 3)
        self.assertEqual(bc.red_value(255, 255, 255), (0.0, False))

    def test_ramp_counts_once(self):
        t = bc.Transitions(1, 20.0, 160.0)
        ups = sum(t.step([v])[0] for v in (0, 8, 16, 24, 32, 40))   # one slow rise
        self.assertEqual(ups, 1)

    def test_bright_flicker_ignored(self):
        # Darker state above 160 cd/m2: not a flash under BT.1702.
        t = bc.Transitions(1, 20.0, 160.0)
        total = sum(sum(t.step([v])) for v in (170, 200, 170, 200, 170))
        self.assertEqual(total, 0)

    def test_area_flashes(self):
        # 4 cells; 10 alternating transitions in 30 frames in 2 cells (50% of the screen).
        fast = list(range(0, 30, 3))
        self.assertEqual(bc.area_flashes([fast, fast, [], []], 4, 30)[0], 5.0)
        # Only 1 cell of 4 (25%, not over 25%): passes.
        self.assertEqual(bc.area_flashes([fast, [], [], []], 4, 30)[0], 0.0)
        # One flash.
        self.assertEqual(bc.area_flashes([[0, 15], [0, 15], [], []], 4, 30)[0], 1.0)

    def test_area_flashes_opposite_phase_and_stagger(self):
        # Two halves flashing in opposite phase: each cell flashes 5 times a second.
        a = list(range(0, 30, 3))
        b = list(range(1, 30, 3))
        self.assertEqual(bc.area_flashes([a, a, b, b], 4, 30)[0], 5.0)
        # Staggered strobe: cells start one frame apart.
        cells = [list(range(i, 30, 3)) for i in range(3)] * 2
        self.assertGreater(bc.area_flashes(cells, 6, 30)[0], 3)

    def test_motion_kind(self):
        w, h = 64, 8
        row = ([0.0] * 4 + [200.0] * 4) * 8
        L0 = row * h
        shifted = (row[-2:] + row[:-2]) * h            # smooth scroll by 2 px
        inverted = [200.0 - v for v in L0]               # phase reversal
        self.assertEqual(bc.motion_kind(L0, L0, w, h, 1), "still")
        self.assertEqual(bc.motion_kind(L0, shifted, w, h, 1, 3), "flow")
        self.assertEqual(bc.motion_kind(L0, inverted, w, h, 1, 3), "moving")   # period 8: shifts under 4

    def test_read_time_counts_everything_on_screen(self):
        blocks = [{"name": "name", "words": 2, "in": 0, "out": 60},
                  {"name": "stat", "words": 10, "in": 0, "out": 60}]
        r = {x["name"]: x for x in bc.read_time(blocks, 30)}
        # 12 words at 160 wpm = 4.5 s; held 2 s: both blocks fail.
        self.assertEqual(r["name"]["words_on_screen"], 12)
        self.assertEqual(r["name"]["need_s"], 4.5)
        self.assertFalse(r["name"]["ok"])
        ok = bc.read_time([{"name": "a", "words": 2, "in": 0, "out": 45}], 30)[0]
        self.assertTrue(ok["ok"])                 # 1.5 s held, needs max(1.0, 0.75)

    def test_stripe_pairs(self):
        line = ([0.0] * 4 + [200.0] * 4) * 10    # 10 regular pairs
        self.assertGreater(bc.stripe_pairs(line)[0], 5)
        flat = [100.0] * 80
        self.assertEqual(bc.stripe_pairs(flat)[0], 0)
        low = ([100.0] * 4 + [110.0] * 4) * 10    # too little contrast
        self.assertEqual(bc.stripe_pairs(low)[0], 0)

    def test_mask_bbox(self):
        w, h = 10, 6
        buf = bytearray(w * h)
        buf[2 * w + 3] = buf[4 * w + 7] = 255
        self.assertEqual(bc.mask_bbox(bytes(buf), w, h, 8), (3, 2, 8, 5))
        self.assertIsNone(bc.mask_bbox(bytes(w * h), w, h, 8))


@unittest.skipUnless(HAVE_FFMPEG, "needs ffmpeg")
class NoRunawayFfmpeg(unittest.TestCase):
    """A --plate that stops decoding once left ffmpeg running for 14 h. Both guards fail on code without them."""

    def test_stalled_input_is_stopped(self):
        d = tempfile.mkdtemp(prefix="bcheck-stall-")
        fifo = os.path.join(d, "never.y4m")
        os.mkfifo(fifo)   # nobody writes: ffmpeg waits forever for a first frame
        code = ("import importlib.util, sys; s = importlib.util.spec_from_file_location('bc', sys.argv[1]); "
                "bc = importlib.util.module_from_spec(s); s.loader.exec_module(bc)\n"
                "try:\n    list(bc.frames(['-i', sys.argv[2]], (8, 8)))\n"
                "except bc.DecodeError as e:\n    print('STOPPED', e)")
        try:
            r = subprocess.run([sys.executable, "-I", "-c", code, SCRIPT, fifo], capture_output=True, text=True,
                               timeout=90, env={**os.environ, "BCHECK_STALL_S": "2"})
            self.assertIn("STOPPED", r.stdout, r.stdout + r.stderr)
            self.assertIn("no frame for 2 s", r.stdout)
        finally:
            fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK) if self._reader_waiting(fifo) else None
            if fd is not None:
                os.close(fd)   # EOF frees an ffmpeg left behind by the old code
            shutil.rmtree(d, ignore_errors=True)

    @staticmethod
    def _reader_waiting(fifo):
        try:
            os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
            return True
        except OSError:
            return False

    def test_plate_input_ends_with_the_clip(self):
        seen = {}

        def fake(src, size, fmt="rgb24", extra=None, graph=None):
            seen["extra"] = extra
            return iter(())
        old = bc.frames
        bc.frames = fake
        try:
            bc.check_safe(["-i", "clip.mov"], 96, 54, "plate.png", False, 2.0)
        finally:
            bc.frames = old
        x = seen["extra"]
        self.assertEqual(x[:2], ["-loop", "1"])
        self.assertIn("-t", x)
        self.assertEqual(x[x.index("-t") + 1], "3.000")
        self.assertLess(x.index("-t"), x.index("-i"), "-t must sit before the plate's -i to bind to it")

    def test_clip_seconds_reads_a_short_clip(self):
        d = tempfile.mkdtemp(prefix="bcheck-len-")
        try:
            clip = os.path.join(d, "c.mov")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=96x54:r=30:d=0.5",
                            clip], check=True)
            self.assertAlmostEqual(bc.clip_seconds(clip, 30), 0.5, 1)
            frames = os.path.join(d, "f")
            os.makedirs(frames)
            for i in range(15):
                open(os.path.join(frames, "%03d.png" % i), "w").close()
            self.assertAlmostEqual(bc.clip_seconds(frames, 30), 0.5, 3)
        finally:
            shutil.rmtree(d, ignore_errors=True)

if __name__ == "__main__":
    unittest.main()
