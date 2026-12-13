"""doctor.py: one line per missing tool, exit 1 when anything is missing.

PATH is a temp folder of stub commands and the module finder is a fake, so the result never
depends on the machine running the tests. No network.
Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests -p 'test_doctor.py'
"""
import io
import json
import os
import stat
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import doctor  # noqa: E402

STUBS = ("python3", "bash", "jq", "ffmpeg", "ffprobe", "node")


def finder_with(missing=(), managed=False, version=(3, 12, 1)):
    return lambda names: {"missing": [n for n in names if n in missing], "managed": managed,
                          "version": list(version)}


class Doctor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for name in STUBS:
            p = os.path.join(self.tmp.name, name)
            with open(p, "w") as f:
                f.write("#!/bin/sh\nexit 0\n")
            os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)

    def tearDown(self):
        self.tmp.cleanup()

    def run_doctor(self, argv=(), finder=None, osname="macos"):
        out = io.StringIO()
        code = doctor.main(list(argv), path=self.tmp.name, finder=finder or finder_with(), osname=osname, out=out)
        return code, out.getvalue().splitlines()

    def test_all_present(self):
        code, lines = self.run_doctor()
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("all tools found"))
        self.assertFalse(any(l.startswith("missing") for l in lines))

    def test_missing_jq_one_line(self):
        os.remove(os.path.join(self.tmp.name, "jq"))
        code, lines = self.run_doctor()
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("missing jq · needed by core hooks"))
        self.assertTrue(lines[0].endswith("fix: brew install jq"))

    def test_line_count_equals_missing(self):
        for t in ("jq", "node", "ffprobe"):
            os.remove(os.path.join(self.tmp.name, t))
        code, lines = self.run_doctor(finder=finder_with(missing=("cv2", "numpy")))
        self.assertEqual(code, 1)
        self.assertEqual(len(lines), 5)
        self.assertTrue(all(l.startswith("missing ") and " · needed by " in l and " · fix: " in l for l in lines))

    def test_apt_fix_on_debian(self):
        os.remove(os.path.join(self.tmp.name, "node"))
        _, lines = self.run_doctor(osname="debian")
        self.assertEqual(lines, [lines[0]])
        self.assertTrue(lines[0].endswith("fix: sudo apt install nodejs"))

    def test_module_fix_uses_same_python_and_pep668_flag(self):
        _, lines = self.run_doctor(finder=finder_with(missing=("cv2",)))
        self.assertTrue(lines[0].startswith("missing OpenCV (cv2)"))
        self.assertTrue(lines[0].endswith("fix: python3 -m pip install --user opencv-python"))
        _, lines = self.run_doctor(finder=finder_with(missing=("PIL",), managed=True))
        self.assertTrue(lines[0].endswith("fix: python3 -m pip install --user --break-system-packages Pillow"))

    def test_old_python_flagged(self):
        code, lines = self.run_doctor(finder=finder_with(version=(3, 6, 9)))
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("missing python3 3.8 or newer (found 3.6.9)"))

    def test_json(self):
        os.remove(os.path.join(self.tmp.name, "ffmpeg"))
        code, lines = self.run_doctor(["--json"])
        self.assertEqual(code, 1)
        data = json.loads("\n".join(lines))
        self.assertEqual([r["tool"] for r in data["missing"]], ["ffmpeg"])
        self.assertEqual(data["platform"], "macos")

    def test_detect_os(self):
        self.assertEqual(doctor.detect_os("Darwin"), "macos")
        with tempfile.NamedTemporaryFile("w", suffix="os-release", delete=False) as f:
            f.write('ID=ubuntu\nID_LIKE=debian\n')
        try:
            self.assertEqual(doctor.detect_os("Linux", f.name), "debian")
        finally:
            os.remove(f.name)
        self.assertEqual(doctor.detect_os("Linux", "/nonexistent-os-release"), "linux")


if __name__ == "__main__":
    unittest.main()
