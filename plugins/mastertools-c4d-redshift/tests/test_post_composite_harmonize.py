"""post-composite skill: run the harmonize self-test (selftest_harmonize.py, 10 checks on synthetic plates with known answers).

The two self-tests live in separate files so each gets its own per-file time budget in tools/run_tests.py.

Run from the repo root: python3 -I -m unittest discover -s plugins/mastertools-c4d-redshift/tests -p 'test_post_composite_harmonize.py'
The self-test needs numpy and OpenCV (cv2) in this python, plus ffmpeg and ffprobe on PATH. When any is
missing, the test is skipped with the reason printed. No network; HOME and the work folder are temp folders.
(The self-test does not import Pillow, so Pillow is not required here.)
"""
import importlib.util
import os
import shutil
import site
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "post-composite", "scripts")


def missing_deps():
    """Names of the self-tests' requirements this python or PATH lacks."""
    gone = [m for m in ("numpy", "cv2") if importlib.util.find_spec(m) is None]
    gone += [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
    return gone


class PostCompositeHarmonizeSelfTest(unittest.TestCase):
    def setUp(self):
        gone = missing_deps()
        if gone:
            reason = "post-composite self-tests skipped: missing %s" % ", ".join(gone)
            print(reason, file=sys.stderr)
            self.skipTest(reason)

    def run_selftest(self, script, expect):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as work:
            # a temp HOME would hide user-installed numpy/cv2; keep this python's user base explicit
            env = dict(os.environ, HOME=home, PYTHONUSERBASE=site.getuserbase())
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), "--keep", work],
                               capture_output=True, text=True, env=env, timeout=900)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        self.assertIn(expect, out)

    def test_harmonize_selftest(self):
        self.run_selftest("selftest_harmonize.py", "10/10")


if __name__ == "__main__":
    unittest.main()
