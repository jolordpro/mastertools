"""The sequence skill's trace check maps Brief measures to plan phases and back.

Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "skills", "sequence", "scripts", "trace_check.py")

BRIEF = """# Brief · test

## Success measures

- **M1.** When a user opens the app, they can see the list. Checked by a screenshot, passing when it shows 3 rows.
- **M2.** When a user saves, the file is written. Checked by a test, passing when it reads back.
- **M3.** When the app restarts, the list is kept. Checked by a restart test, passing when rows match.
"""

PLAN = """# Plan

## Phases

### 1 · Skeleton
- Delivers: enabling

### 2 · List
- Delivers: M1, M3

### 3 · Save
- Delivers: M2

## Later
### not a phase
"""


class TraceCheck(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="trace-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def files(self, brief=BRIEF, plan=PLAN):
        for name, text in (("BRIEF.md", brief), ("PLAN.md", plan)):
            if text is not None:
                with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
                    f.write(text)

    def run_check(self, *extra):
        return subprocess.run([sys.executable, "-I", SCRIPT, self.d, *extra], capture_output=True, text=True,
                              timeout=60)

    def test_every_measure_delivered_passes(self):
        self.files()
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Trace check: PASS (3 measures)", r.stdout)
        self.assertIn("| M2 | 3 · Save |", r.stdout)

    def test_orphan_measure_fails(self):
        self.files(plan=PLAN.replace("- Delivers: M2", "- Delivers: enabling"))
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("| M2 | ORPHAN |", r.stdout)
        self.assertIn("M2 is delivered by no phase", r.stdout)

    def test_phase_naming_unknown_measure_fails(self):
        self.files(plan=PLAN.replace("- Delivers: M2", "- Delivers: M2, M9"))
        r = self.run_check()
        self.assertEqual(r.returncode, 1)
        self.assertIn("names M9", r.stdout)

    def test_phase_without_delivers_fails(self):
        self.files(plan=PLAN.replace("- Delivers: enabling\n", ""))
        self.assertEqual(self.run_check().returncode, 1)

    def test_missing_file_exits_2(self):
        self.files(plan=None)
        self.assertEqual(self.run_check().returncode, 2)
        self.assertEqual(subprocess.run([sys.executable, "-I", SCRIPT, os.path.join(self.d, "nope")],
                                        capture_output=True, text=True, timeout=60).returncode, 2)

    def test_brief_only(self):
        self.files(plan=None)
        r = self.run_check("--brief-only")
        self.assertEqual(r.returncode, 0, r.stdout)  # PLAN.md isn't read
        self.assertNotIn("| Phase |", r.stdout)

    def test_brief_only_checks_form_and_count(self):
        two = BRIEF.split("- **M3.**")[0]
        self.files(brief=two, plan=None)
        r = self.run_check("--brief-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("at least 3 needed", r.stdout)
        self.files(brief=BRIEF.replace("Checked by a test, passing when it reads back.", "Tested."), plan=None)
        r = self.run_check("--brief-only")
        self.assertEqual(r.returncode, 1)
        self.assertIn("M2 is not in the When / Checked by form", r.stdout)


if __name__ == "__main__":
    unittest.main()
