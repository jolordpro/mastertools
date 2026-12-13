"""timecard timelog.py: ledger creation, saved-time arithmetic, refusals, and where it writes.

Every run gets a temp working folder, a temp HOME and an explicit --ledger path in a temp
folder, and the test checks that nothing appears in HOME. Standard library only, no network.
Run: python3 -I plugins/mastertools-ledgers/tests/test_timelog.py
"""
import csv
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = PLUGIN / "skills" / "timecard" / "scripts" / "timelog.py"
HEADER = ("date,user,task,event,benchmark_min,benchmark_source,runtime_min,"
          "review_min,saved_min,build_cost_min,notes,schema_version")


class Timelog(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="timelog-test-"))
        self.home = self.tmp / "home"
        self.work = self.tmp / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.ledger = self.tmp / "ledgers" / "time-savings.csv"

    def tearDown(self):
        self.assertEqual(list(self.home.iterdir()), [], "timelog.py wrote under HOME")
        shutil.rmtree(self.tmp)

    def run_tl(self, *args, ledger=None):
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.home),
               "USER": "tester", "LOGNAME": "tester"}
        cmd = [sys.executable, "-I", str(SCRIPT), "--ledger", str(ledger or self.ledger), *args]
        return subprocess.run(cmd, cwd=self.work, env=env, capture_output=True, text=True,
                              timeout=60)

    def ok(self, *args, **kw):
        r = self.run_tl(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def rows(self):
        with self.ledger.open(newline="") as f:
            return list(csv.DictReader(f))

    # ---- init -------------------------------------------------------------------------

    def test_init_creates_csv_with_header(self):
        r = self.ok("init")
        self.assertTrue(self.ledger.is_file())
        self.assertEqual(self.ledger.read_text().splitlines(), [HEADER])
        self.assertIn("created ledger", r.stdout)
        self.assertEqual(list(self.work.iterdir()), [], "init wrote outside --ledger")

    def test_init_twice_keeps_the_file(self):
        self.ok("init")
        self.ok("log-build", "--task", "t", "--minutes", "5", "--user", "u")
        r = self.ok("init")
        self.assertIn("already exists", r.stdout)
        self.assertEqual(len(self.rows()), 1)

    # ---- arithmetic -------------------------------------------------------------------

    def test_log_run_saved_is_benchmark_minus_runtime_and_review(self):
        self.ok("log-run", "--task", "resize", "--runtime-min", "3", "--review-min", "4",
                "--benchmark", "45", "--source", "user_stated", "--user", "u")
        row = self.rows()[0]
        self.assertEqual(row["event"], "run")
        self.assertEqual(row["benchmark_min"], "45")
        self.assertEqual(row["benchmark_source"], "user_stated")
        self.assertEqual(row["runtime_min"], "3.00")
        self.assertEqual(row["review_min"], "4")
        self.assertEqual(row["saved_min"], "38.00")  # 45 - (3 + 4)
        self.assertEqual(row["schema_version"], "1")

    def test_runtime_seconds_convert_to_minutes(self):
        self.ok("log-run", "--task", "t", "--runtime-sec", "90", "--benchmark", "10",
                "--source", "user_timed", "--user", "u")
        row = self.rows()[0]
        self.assertEqual(row["runtime_min"], "1.50")
        self.assertEqual(row["saved_min"], "8.50")  # 10 - (1.5 + 0)

    def test_negative_saving_stands(self):
        self.ok("log-run", "--task", "t", "--runtime-min", "20", "--review-min", "5",
                "--benchmark", "10", "--source", "user_stated", "--user", "u")
        self.assertEqual(self.rows()[0]["saved_min"], "-15.00")

    def test_no_benchmark_leaves_saved_blank(self):
        r = self.ok("log-run", "--task", "t", "--runtime-min", "2", "--user", "u")
        row = self.rows()[0]
        self.assertEqual(row["benchmark_source"], "none")
        self.assertEqual(row["saved_min"], "")
        self.assertIn("saved=unknown", r.stdout)

    def test_log_build_records_cost(self):
        self.ok("log-build", "--task", "t", "--minutes", "30", "--user", "u")
        row = self.rows()[0]
        self.assertEqual(row["event"], "build")
        self.assertEqual(row["build_cost_min"], "30")
        self.assertEqual(row["saved_min"], "")

    def test_summary_nets_build_cost_and_finds_payback(self):
        self.ok("log-build", "--task", "t", "--minutes", "30", "--user", "u")
        for _ in range(3):  # each run saves 20 - (2 + 3) = 15
            self.ok("log-run", "--task", "t", "--runtime-min", "2", "--review-min", "3",
                    "--benchmark", "20", "--source", "user_stated", "--user", "u")
        self.ok("log-run", "--task", "t", "--runtime-min", "1", "--benchmark", "100",
                "--source", "estimated", "--user", "u")
        out = self.ok("summary").stdout
        self.assertIn("gross saved (verified): 45.0m", out)
        self.assertIn("build cost:             30.0m", out)
        self.assertIn("net saved:              15.0m", out)
        self.assertIn("payback:                run 2 of 3", out)
        self.assertIn("estimated-source rows (excluded from net): 1.6h (99.0m)", out)
        self.assertIn("TOTAL net saved (verified benchmarks): 15.0m", out)

    def test_summary_reports_unpaid_gap(self):
        self.ok("log-build", "--task", "t", "--minutes", "60", "--user", "u")
        self.ok("log-run", "--task", "t", "--runtime-min", "5", "--benchmark", "15",
                "--source", "user_stated", "--user", "u")
        out = self.ok("summary").stdout
        self.assertIn("net saved:              -50.0m", out)
        self.assertIn("50.0m to go", out)

    # ---- refusals: nothing written --------------------------------------------------

    def assert_refused(self, *args):
        r = self.run_tl(*args)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.ledger.exists(), f"refused input still wrote: {args}")
        return r

    def test_negative_build_minutes_refused(self):
        self.assert_refused("log-build", "--task", "t", "--minutes", "-5", "--user", "u")

    def test_negative_benchmark_refused(self):
        self.assert_refused("log-run", "--task", "t", "--runtime-min", "1", "--benchmark", "-10",
                            "--source", "user_stated", "--user", "u")

    def test_benchmark_without_source_refused(self):
        self.assert_refused("log-run", "--task", "t", "--runtime-min", "1", "--benchmark", "10",
                            "--user", "u")

    def test_source_without_benchmark_refused(self):
        self.assert_refused("log-run", "--task", "t", "--runtime-min", "1",
                            "--source", "user_stated", "--user", "u")

    def test_missing_runtime_refused(self):
        self.assert_refused("log-run", "--task", "t", "--benchmark", "10",
                            "--source", "user_stated", "--user", "u")

    def test_non_numeric_minutes_refused(self):
        self.assert_refused("log-build", "--task", "t", "--minutes", "lots", "--user", "u")

    def test_unknown_source_refused(self):
        self.assert_refused("log-run", "--task", "t", "--runtime-min", "1", "--benchmark", "10",
                            "--source", "guessed", "--user", "u")

    def test_foreign_header_refused_without_appending(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text("task,date\n", encoding="utf-8")
        r = self.run_tl("log-build", "--task", "t", "--minutes", "5", "--user", "u")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.ledger.read_text(encoding="utf-8"), "task,date\n")

    def test_negative_review_is_clamped_not_credited(self):
        self.ok("log-run", "--task", "t", "--runtime-min", "2", "--review-min", "-30",
                "--benchmark", "10", "--source", "user_stated", "--user", "u")
        row = self.rows()[0]
        self.assertEqual(row["review_min"], "0")
        self.assertEqual(row["saved_min"], "8.00")
        self.assertIn("review-clamped-from-negative", row["notes"])

    # ---- spreadsheet safety and check ------------------------------------------------

    def test_formula_text_is_neutralized_and_check_passes(self):
        self.ok("log-build", "--task", "=SUM(A1)", "--minutes", "1", "--user", "@u",
                "--notes", "+cmd")
        row = self.rows()[0]
        self.assertEqual(row["task"], "'=SUM(A1)")
        self.assertEqual(row["user"], "'@u")
        self.assertEqual(row["notes"], "'+cmd")
        self.assertIn("no issues found", self.ok("check").stdout)

    def test_check_flags_an_unsafe_hand_written_row(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text(HEADER + "\n2026-01-01 10:00,u,=HACK(),build,,,,,,5,,1\n",
                               encoding="utf-8")
        r = self.run_tl("check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("formula character", r.stdout)


if __name__ == "__main__":
    unittest.main()
