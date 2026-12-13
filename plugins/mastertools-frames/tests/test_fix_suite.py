"""Runs the fix.py suite (skills/composition/scripts/tests_fix/run_tests.py) as one unittest case.

The suite draws its own synthetic images and needs numpy, OpenCV (cv2) and Pillow (PIL). Without them this
prints why it skipped and exits 0. Run: `python3 -I tests/test_fix_suite.py` from the plugin folder, or
unittest discovery. No network, no files outside a temp folder.
"""
import importlib.util
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SUITE = os.path.join(os.path.dirname(HERE), "skills", "composition", "scripts", "tests_fix", "run_tests.py")

MISSING = [m for m in ("numpy", "cv2", "PIL") if importlib.util.find_spec(m) is None]
SKIP_REASON = ("needs numpy, OpenCV (cv2) and Pillow (PIL); missing: %s" % ", ".join(MISSING)) if MISSING else ""


@unittest.skipIf(MISSING, SKIP_REASON)
class FixSuite(unittest.TestCase):
    def test_run_tests_passes(self):
        self.assertTrue(os.path.isfile(SUITE), "suite not found: %s" % SUITE)
        r = subprocess.run([sys.executable, "-I", SUITE], capture_output=True, text=True, timeout=600)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, "fix.py suite failed:\n" + out[-4000:])
        self.assertIn(" passed, 0 failed", out)


if __name__ == "__main__":
    if MISSING:
        print("skipped: test_fix_suite " + SKIP_REASON)
        sys.exit(0)
    unittest.main()
