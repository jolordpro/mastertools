"""End-to-end flash and pattern tests for motion-critique's broadcast_check.py.

Run: python3 -I tests/test_broadcast_check_flash.py (standard library only, temp files only, no network).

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
class FlashAndPattern(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="bcheck-flash-")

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
        for l in out.splitlines():
            if l.strip().startswith(label + ":"):
                return l.strip()
        self.fail("no %s: line; the check printed:\n%s" % (label, out[-3000:]))

    def test_fast_flash_fails_slow_passes(self):
        on = "if(mod(floor(N/3),2),255,0)"            # 5 flashes a second
        rc, out = self.run_check(self.clip("fast", on, on, on))
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.line(out, "Flash").startswith("Flash: fail"), out)
        slow = "if(mod(floor(N/30),2),255,0)"         # one change a second
        rc, out = self.run_check(self.clip("slow", slow, slow, slow, 3))
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.line(out, "Flash").startswith("Flash: pass"), out)

    def test_small_flash_passes(self):
        # Fast flashing in under 25% of the screen is allowed.
        on = "if(lt(X,60)*mod(floor(N/3),2),255,0)"
        rc, out = self.run_check(self.clip("small", on, on, on))
        self.assertTrue(self.line(out, "Flash").startswith("Flash: pass"), out)

    def test_red_flash_fails(self):
        on = "if(mod(floor(N/3),2),255,0)"
        rc, out = self.run_check(self.clip("red", on, "0", "0"))
        self.assertTrue(self.line(out, "Red flash").startswith("Red flash: fail"), out)

    def test_stripes_fail(self):
        st = "if(mod(floor(X/8),2),255,0)"
        rc, out = self.run_check(self.clip("stripes", st, st, st, 1))
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.line(out, "Pattern").startswith("Pattern: fail"), out)

    def test_opposite_phase_flash_fails(self):
        # Left and right halves flash 5 times a second in opposite phase: average stays flat.
        e = "if(eq(lt(X,192),mod(floor(N/3),2)),255,0)"
        rc, out = self.run_check(self.clip("antiphase", e, e, e))
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.line(out, "Flash").startswith("Flash: fail"), out)

    def test_staggered_flash_fails(self):
        # Six vertical bands, each strobing 5 times a second, one frame apart.
        e = "if(mod(floor((N+floor(X/64))/3),2),255,0)"
        rc, out = self.run_check(self.clip("stagger", e, e, e))
        self.assertEqual(rc, 1, out)
        self.assertTrue(self.line(out, "Flash").startswith("Flash: fail"), out)

    def test_scrolling_stripes_use_still_limit(self):
        # 30% of the screen in stripes scrolling smoothly one way: over 25%, under 40%.
        e = "if(lt(Y,65)*mod(floor((X+2*N)/8),2),255,0)"
        rc, out = self.run_check(self.clip("scroll", e, e, e, 1))
        self.assertTrue(self.line(out, "Pattern").startswith("Pattern: pass"), out)
        # Known, accepted: each spot under a fast scroll alternates light and dark, so Flash
        # fails per cell, but the line names the scroll and asks for a certified check.
        fl = self.line(out, "Flash")
        self.assertTrue(fl.startswith("Flash: fail") and "scrolling stripe" in fl, out)
        # The same stripes reversing phase every frame fail.
        e = "if(lt(Y,65)*mod(floor(X/8)+N,2),255,0)"
        rc, out = self.run_check(self.clip("reverse", e, e, e, 1))
        self.assertTrue(self.line(out, "Pattern").startswith("Pattern: fail"), out)

    def test_exr_lookup_table_encodes_like_srgb(self):
        # Linear 0.18 is sRGB code ~118 (0.18 -> 0.4613). Read as display-encoded it would be 46.
        d = os.path.join(self.dir, "lvl")
        os.makedirs(d, exist_ok=True)
        src = os.path.join(d, "flat.exr")
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "color=black:s=16x16:d=0.04,format=gbrpf32le,geq=r='0.18':g='0.18':b='0.18'",
                            "-frames:v", "1", "-pix_fmt", "gbrpf32le", src], capture_output=True)
        if r.returncode:
            self.skipTest("this ffmpeg can't write float EXR")
        png = bc.exr_to_display(src, d)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                             capture_output=True).stdout
        self.assertTrue(raw and all(116 <= v <= 120 for v in raw[:48]), list(raw[:6]))

    def test_linear_exr_is_encoded(self):
        # A scene-linear strobe between 0 and 0.18 (sRGB code ~118, ~37 cd/m2) must fail.
        # Read as display-encoded, 0.18 would be ~2 cd/m2 and pass.
        d = os.path.join(self.dir, "exr")
        os.makedirs(d, exist_ok=True)
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "color=black:s=64x36:r=30:d=2,format=gbrpf32le,"
                            "geq=r='0.18*mod(floor(N/3),2)':g='0.18*mod(floor(N/3),2)':b='0.18*mod(floor(N/3),2)'",
                            "-pix_fmt", "gbrpf32le", os.path.join(d, "f%03d.exr")], capture_output=True)
        if r.returncode:
            self.skipTest("this ffmpeg can't write float EXR: " + r.stderr.decode()[-200:])
        rc, out = self.run_check(d, "--fps", "30")
        self.assertTrue(self.line(out, "Flash").startswith("Flash: fail"), out)
        # The same frames through the lookup-table path (newer ffmpeg has no apply_trc) must fail too.
        os.environ["BCHECK_NO_APPLY_TRC"] = "1"
        try:
            rc, out = self.run_check(d, "--fps", "30")
        finally:
            del os.environ["BCHECK_NO_APPLY_TRC"]
        self.assertTrue(self.line(out, "Flash").startswith("Flash: fail"), out)
        self.assertIn("lookup table", out)
        self.assertEqual(bc.trc_args("a.png"), [])

if __name__ == "__main__":
    unittest.main()
