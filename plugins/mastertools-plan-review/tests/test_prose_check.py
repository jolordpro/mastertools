"""Tests for shakedown's prose check (references/core/assets/prose_check.py).

Run from the plugin folder:
  python3 -I -m unittest discover -s tests
Standard library only, no network. Every run passes --rules with the bundled
rules file and an empty HOME, so a rules file in the user's own config never
changes the result.
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ASSETS = (Path(__file__).resolve().parent.parent / "skills" / "shakedown"
          / "references" / "core" / "assets")
SCRIPT = ASSETS / "prose_check.py"
RULES = ASSETS / "prose-rules.txt"

DASH = "—"

BAD = (
    "# Verdict\n\n"
    f"The build is really close {DASH} two gaps remain {DASH} both small.\n"
)

CODE_ONLY = (
    "# Verdict\n\n"
    "The build passes. The `really` flag is code, and so is "
    f"`a {DASH} b {DASH} c`.\n\n"
    "```\n"
    f"really {DASH} leverage {DASH} quoted code is evidence\n"
    "```\n"
)

CLEAN = (
    "# Verdict\n\n"
    f"The build passes {DASH} one low finding.\n\n"
    f"A second paragraph may carry its own dash {DASH} once.\n\n"
    "| Finding | Severity |\n"
    "|---|---|\n"
    "| Typo in the footer | Low |\n"
)


def load_module():
    sys.dont_write_bytecode = True  # keep the shipped assets folder free of caches
    spec = importlib.util.spec_from_file_location("prose_check", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ProseCheckCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = dict(os.environ, HOME=self.tmp.name)

    def run_check(self, text):
        report = Path(self.tmp.name) / "REPORT.md"
        report.write_text(text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(report), "--rules", str(RULES)],
            capture_output=True, text=True, env=self.env, timeout=60)

    def test_banned_word_and_two_dashes_fail(self):
        r = self.run_check(BAD)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('banned word "really"', r.stdout)
        self.assertIn("2 em dashes in one paragraph (max 1)", r.stdout)

    def test_code_blocks_and_inline_code_are_skipped(self):
        r = self.run_check(CODE_ONLY)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("prose check: passed", r.stdout)

    def test_clean_report_passes(self):
        r = self.run_check(CLEAN)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("prose check: passed", r.stdout)

    def test_selftest_passes(self):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--selftest"],
                           capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class ProseCheckFunction(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.rules = self.mod.load_rules(str(RULES))

    def test_bundled_rules_load(self):
        self.assertEqual(self.rules["dashes"], 1)
        self.assertIn("really", self.rules["words"])

    def test_dash_limit_is_per_paragraph(self):
        problems = self.mod.check(BAD, self.rules)
        dash = [p for p in problems if "em dashes" in p]
        self.assertEqual(len(dash), 1, problems)
        self.assertTrue(dash[0].startswith("line 3:"), dash)

    def test_word_inside_hyphenated_term_is_not_flagged(self):
        problems = self.mod.check("A just-in-time build.\n", self.rules)
        self.assertEqual(problems, [])
        self.assertEqual(self.mod.check("A not-very build.\n", self.rules), [])


if __name__ == "__main__":
    unittest.main()
