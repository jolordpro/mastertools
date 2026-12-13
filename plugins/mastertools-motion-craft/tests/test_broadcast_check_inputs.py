"""End-to-end safe-area, read-time and input-handling tests for motion-critique's broadcast_check.py.

Run: python3 -I tests/test_broadcast_check_inputs.py (standard library only, temp files only, no network).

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
class SafeAreasAndInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="bcheck-inputs-")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def clip(self, name, expr_r, expr_g, expr_b, d=2):
        out = os.path.join(self.dir, name + ".mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"color=black:s=384x216:r=30:d={d},geq=r='{expr_r}':g='{expr_g}':b='{expr_b}'",
                        "-pix_fmt", "yuv444p", "-c:v", "libx264", "-crf", "8", out], check=True)
        return out

    def run_check(self, *args):
        p = subprocess.run([sys.executable, "-I", SCRIPT, *args], capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout + p.stderr

    def line(self, out, label):
        return next(l.strip() for l in out.splitlines() if l.strip().startswith(label + ":"))

    def test_safe_area_with_plate(self):
        plate = os.path.join(self.dir, "plate.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=0x202020:s=384x216",
                        "-frames:v", "1", plate], check=True)
        g = "if(between(X,{a},{b})*between(Y,80,120),230,32)"
        near_edge = self.clip("edge", g.format(a=4, b=60), g.format(a=4, b=60), g.format(a=4, b=60), 0.5)
        rc, out = self.run_check(near_edge, "--plate", plate)
        self.assertTrue(self.line(out, "Safe areas").startswith("Safe areas: fail"), out)
        self.assertIn("left", self.line(out, "Safe areas"))
        centred = self.clip("centre", g.format(a=150, b=230), g.format(a=150, b=230), g.format(a=150, b=230), 0.5)
        rc, out = self.run_check(centred, "--plate", plate)
        self.assertTrue(self.line(out, "Safe areas").startswith("Safe areas: pass"), out)

    def test_safe_area_with_alpha_frames(self):
        d = os.path.join(self.dir, "alpha")
        os.makedirs(d, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=black:s=384x216:r=30:d=0.2,format=rgba,"
                        "geq=r=255:g=255:b=255:a='if(between(X,370,381)*between(Y,90,110),255,0)'",
                        os.path.join(d, "f%03d.png")], check=True)
        rc, out = self.run_check(d, "--fps", "30", "--alpha")
        self.assertTrue(self.line(out, "Safe areas").startswith("Safe areas: fail"), out)
        self.assertIn("right", self.line(out, "Safe areas"))

    def test_text_json_read_time_and_title_safe(self):
        clip = self.clip("plain", "0", "0", "0", 1)
        tj = os.path.join(self.dir, "text.json")
        with open(tj, "w") as f:
            json.dump([{"name": "ticker", "text": "The home side hosts the visitors at eight tonight on the network",
                        "in": 0, "out": 30, "box": [2, 190, 380, 20]}], f)
        rc, out = self.run_check(clip, "--text", tj)
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.line(out, "Read time").startswith("Read time: fail"), out)
        self.assertIn("title safe", self.line(out, "Safe areas"))

    def frame_folder(self, name, n, graph="testsrc2=s=320x180:r=30"):
        d = os.path.join(self.dir, name)
        os.makedirs(d, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", graph, "-frames:v", str(n),
                        os.path.join(d, "f%04d.png")], check=True)
        return d, sorted(os.listdir(d))

    def truncate(self, path):
        size = os.path.getsize(path)
        with open(path, "r+b") as f:
            f.truncate(size // 2)

    def test_corrupt_frame_is_bad_input(self):
        # A few broken frames: ffmpeg would drop them and exit 0; -xerror makes it fail.
        d, files = self.frame_folder("corrupt", 60)
        for f in files[30:32]:
            self.truncate(os.path.join(d, f))
        rc, out = self.run_check(d, "--fps", "30")
        self.assertEqual(rc, 2, out)

    def test_many_errors_do_not_hang(self):
        # Hundreds of broken frames write far more than a pipe holds to stderr.
        d, files = self.frame_folder("manybad", 600)
        for f in files[3:]:
            self.truncate(os.path.join(d, f))
        rc, out = self.run_check(d, "--fps", "30")      # run_check times out at 120 s
        self.assertEqual(rc, 2, out)

    def test_no_content_is_not_run(self):
        plate = os.path.join(self.dir, "black.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=384x216",
                        "-frames:v", "1", plate], check=True)
        rc, out = self.run_check(self.clip("blank", "0", "0", "0", 0.3), "--plate", plate)
        self.assertTrue(self.line(out, "Safe areas").startswith("Safe areas: not run"), out)

    def test_decode_error_propagates(self):
        def boom(*a, **k):
            raise bc.DecodeError("broken")
            yield b""
        old = bc.frames
        bc.frames = boom
        try:
            self.assertRaises(bc.DecodeError, bc.check_pattern, ["-i", "x"], 2)
        finally:
            bc.frames = old

    def test_bad_plate_exits_2(self):
        bad = os.path.join(self.dir, "bad.png")
        with open(bad, "wb") as f:
            f.write(b"not an image")
        rc, out = self.run_check(self.clip("plain2", "0", "0", "0", 0.3), "--plate", bad)
        self.assertEqual(rc, 2, out)

    def test_alpha_on_opaque_source_exits_2(self):
        rc, out = self.run_check(self.clip("opaque", "0", "0", "0", 0.3), "--alpha")
        self.assertEqual(rc, 2, out)

    def test_folder_with_brackets_and_stray_file(self):
        d = os.path.join(self.dir, "shot [v2]")
        os.makedirs(d, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=96x54:r=30:d=0.3",
                        os.path.join(d, "f%03d.png")], check=True)
        with open(os.path.join(d, "notes.txt"), "w") as f:
            f.write("x")
        rc, out = self.run_check(d, "--fps", "30")
        self.assertEqual(rc, 0, out)
        self.assertIn("9 frames", out + json.dumps(self.res(d)))

    def res(self, d):
        j = os.path.join(self.dir, "r.json")
        self.run_check(d, "--fps", "30", "--json", j)
        r = json.load(open(j))["results"]
        return f"{r['flash']['frames']} frames"

    def test_bad_input(self):
        rc, out = self.run_check(os.path.join(self.dir, "missing.mp4"))
        self.assertEqual(rc, 2, out)

if __name__ == "__main__":
    unittest.main()
