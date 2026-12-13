"""Tests for the small motion-craft scripts: bezier_settle.py, move_speed.py, validate_tokens.py.

Standard library only, no network, temp files only. Run from anywhere: python3 -I tests/test_motion_scripts.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRITIQUE = os.path.join(PLUGIN, "skills", "motion-critique", "scripts")
ARCHITECT = os.path.join(PLUGIN, "skills", "motion-system-architect", "scripts")


def run(script, *args):
    return subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, timeout=60)


def valid_tokens():
    """A small four-tier DTCG motion file with reduced and instant modes on every duration and transition."""
    ns = "dev.motion-system"
    modes = {"reduced": {"value": 0, "unit": "ms"}, "instant": {"value": 0, "unit": "ms"}}
    return {
        "primitive": {
            "duration": {
                "$type": "duration",
                "300": {"$value": {"value": 300, "unit": "ms"}, "$extensions": {ns: {"modes": modes}}},
            },
            "easing": {
                "$type": "cubicBezier",
                "standard": {"$value": [0.2, 0, 0, 1]},
            },
        },
        "semantic": {
            "duration": {
                "$type": "duration",
                "move": {
                    "$value": "{primitive.duration.300}",
                    "$description": "Time for an element to travel to its new place.",
                    "$extensions": {ns: {"semanticRole": "move", "modes": modes, "status": "active",
                                         "reducedMotion": {"strategy": "fade"}}},
                },
            },
            "easing": {
                "$type": "cubicBezier",
                "move": {
                    "$value": "{primitive.easing.standard}",
                    "$description": "Curve for an element travelling to its new place.",
                    "$extensions": {ns: {"semanticRole": "move", "status": "active"}},
                },
            },
        },
    }


class BezierSettle(unittest.TestCase):
    SCRIPT = os.path.join(CRITIQUE, "bezier_settle.py")

    def test_linear_reaches_half_at_half_time(self):
        r = run(self.SCRIPT, "0", "0", "1", "1", "400")
        self.assertEqual(r.returncode, 0, r.stderr)
        line = next(l for l in r.stdout.splitlines() if "50% of travel" in l)
        self.assertIn("0.500", line)
        self.assertIn("(200 ms)", line)
        self.assertIn("overshoot: none", r.stdout)

    def test_strong_ease_out_reads_as_cut_on_a_short_move(self):
        r = run(self.SCRIPT, "0", "0.9", "0.1", "1", "60")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reads as a cut", r.stdout)

    def test_bad_x_is_refused(self):
        r = run(self.SCRIPT, "1.5", "0", "0.5", "1")
        self.assertEqual(r.returncode, 2)


class MoveSpeed(unittest.TestCase):
    def test_selftest_passes(self):
        r = run(os.path.join(CRITIQUE, "move_speed.py"), "--selftest")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("PASS", r.stdout)


class ValidateTokens(unittest.TestCase):
    SCRIPT = os.path.join(ARCHITECT, "validate_tokens.py")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, data):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return p

    def test_valid_file_passes(self):
        r = run(self.SCRIPT, self.write("ok.tokens.json", valid_tokens()))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("0 error(s)", r.stdout)

    def test_bad_duration_unit_fails(self):
        data = valid_tokens()
        data["primitive"]["duration"]["300"]["$value"] = {"value": 300, "unit": "frames"}
        r = run(self.SCRIPT, self.write("bad-unit.tokens.json", data))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("unit must be 'ms' or 's'", r.stdout)

    def test_negative_duration_fails(self):
        data = valid_tokens()
        data["primitive"]["duration"]["300"]["$value"] = {"value": -5, "unit": "ms"}
        r = run(self.SCRIPT, self.write("negative.tokens.json", data))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("non-negative number", r.stdout)

    def test_unreadable_file_exits_2(self):
        p = os.path.join(self.tmp.name, "broken.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{ not json")
        self.assertEqual(run(self.SCRIPT, p).returncode, 2)

    def test_shipped_example_has_no_errors(self):
        example = os.path.join(PLUGIN, "skills", "motion-system-architect", "assets", "example-tokens.json")
        r = run(self.SCRIPT, example)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
