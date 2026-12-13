"""Career strategist scripts: funnel.py, warm_paths.py and scan_postings.py, offline.

All fixtures are synthetic: fictional companies (Example Labs, Sample Co), placeholder people
(Person A, Person B, ...) and example.com addresses. Every test runs with socket.socket patched to
raise, so any attempt to reach the network fails the test; scan_postings.py gets canned JSON
through a patched urllib.request.urlopen. Temp files only.
Standard library only. Run: python3 -I plugins/mastertools-career/tests/test_career_scripts.py
"""
import contextlib
import csv
import io
import json
import os
import pathlib
import shutil
import socket
import sys
import tempfile
import unittest
from unittest import mock

PLUGIN = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = PLUGIN / "skills" / "motion-design-career-strategist" / "scripts"

# -I leaves the scripts' folder off sys.path, so add it before importing.
sys.dont_write_bytecode = True  # leave no __pycache__ inside the plugin
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import funnel  # noqa: E402
import scan_postings  # noqa: E402
import warm_paths  # noqa: E402


class NetworkBlocked(AssertionError):
    pass


def _no_network(*a, **k):
    raise NetworkBlocked("network access attempted during an offline test")


class Offline(unittest.TestCase):
    """Blocks sockets for every test and gives each one a temp folder."""

    def setUp(self):
        patcher = mock.patch.object(socket, "socket", side_effect=_no_network)
        patcher.start()
        self.addCleanup(patcher.stop)
        conn = mock.patch.object(socket, "create_connection", side_effect=_no_network)
        conn.start()
        self.addCleanup(conn.stop)
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="career-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)

    def capture(self, fn, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = fn(argv)
        return code, buf.getvalue()


class GuardWorks(Offline):
    def test_socket_is_blocked(self):
        with self.assertRaises(NetworkBlocked):
            socket.socket()

    def test_unpatched_fetch_cannot_reach_the_network(self):
        with self.assertRaises(Exception):
            scan_postings.http_json("https://boards-api.example.com/none")


# ---------------------------------------------------------------- funnel.py

def tracker_rows():
    """20 resolved referral applications that clear the screens and stall at hiring manager -> panel,
    plus one active row that has been quiet long enough (by --today) to count as no response."""
    rows = []
    n = 0

    def add(stage, status, k, applied="2026-09-01", last="2026-10-15"):
        nonlocal n
        for _ in range(k):
            n += 1
            rows.append({"company": "Example Co %02d" % n, "role": "Senior Motion Designer",
                         "channel": "Referral", "stage": stage, "status": status,
                         "applied_date": applied, "last_update": last, "notes": ""})

    add("Applied", "Rejected", 4)
    add("Recruiter screen", "Rejected", 2)
    add("Hiring manager", "Rejected", 13)
    add("Panel", "Rejected", 1)
    add("Applied", "Active", 1, applied="2026-10-01", last="")
    return rows


class Funnel(Offline):
    def write_tracker(self, rows):
        path = self.tmp / "tracker.csv"
        cols = ["company", "role", "channel", "stage", "status", "applied_date", "last_update", "notes"]
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
        return path

    def report(self, *extra):
        path = self.write_tracker(tracker_rows())
        code, out = self.capture(funnel.main, [str(path), "--format", "json", "--today", "2026-12-01",
                                               *extra])
        self.assertEqual(code, 0)
        return json.loads(out)

    def test_finds_the_leaking_stage(self):
        rep = self.report()
        d = rep["diagnosis"]
        self.assertEqual(d["status"], "leak", d)
        self.assertEqual(d["leak"]["transition"], "hiring_manager->panel")
        self.assertEqual((d["leak"]["k"], d["leak"]["n"]), (1, 14))
        self.assertIn("portfolio", d["leak"]["likely_cause_heuristic"])

    def test_counts_only_resolved_rows(self):
        stages = self.report()["overall"]["stages"]
        # applied: 20 resolved + 1 active row quiet 61 days (counted as no response) = 21; 16 advanced
        self.assertEqual((stages[0]["k"], stages[0]["n"]), (16, 21))
        self.assertEqual((stages[1]["k"], stages[1]["n"]), (14, 16))

    def test_fixed_today_ages_the_quiet_row(self):
        rep = self.report()
        self.assertEqual(rep["today"], "2026-12-01")
        self.assertEqual(len(rep["stale"]), 1)
        self.assertEqual(rep["stale"][0]["days_since_update"], 61)
        self.assertTrue(rep["stale"][0]["counted_as_no_response"])

    def test_labels_are_interpreted_and_reported(self):
        dc = self.report()["data_check"]
        self.assertEqual(dc["rows_read"], 21)
        self.assertEqual(dc["rows_used"], 21)
        self.assertEqual(dc["skipped"], [])

    def test_too_few_rows_withholds_a_diagnosis(self):
        path = self.write_tracker(tracker_rows()[:3])
        code, out = self.capture(funnel.main, [str(path), "--format", "json", "--today", "2026-12-01"])
        self.assertEqual(json.loads(out)["diagnosis"]["status"], "too_few")

    def test_missing_column_is_refused(self):
        path = self.tmp / "bad.csv"
        path.write_text("company,role,stage,status\nExample Co,Motion Designer,Applied,Active\n",
                        encoding="utf-8")
        with self.assertRaises(SystemExit) as cm:
            self.capture(funnel.main, [str(path), "--today", "2026-12-01"])
        self.assertIn("channel", str(cm.exception.code))


# ---------------------------------------------------------------- warm_paths.py

CONNECTIONS = """Notes:
"When exporting your connection data, you may notice that some of the email addresses are missing."

First Name,Last Name,URL,Email Address,Company,Position,Connected On
Person,A,https://www.linkedin.com/in/example-person-a,person.a@example.com,Example Labs Inc.,Design Manager,05 Nov 2026
Person,B,https://www.linkedin.com/in/example-person-b,,Example Labs,Senior Motion Designer,01 Jan 2025
Person,C,https://www.linkedin.com/in/example-person-c,person.c@example.com,Sample Co,Technical Recruiter,12 Mar 2026
Person,D,https://www.linkedin.com/in/example-person-d,person.d@example.com,Exampel Labs,Animator,20 Jun 2026
Person,E,https://www.linkedin.com/in/example-person-e,person.e@example.com,Unrelated Studio,Producer,02 Feb 2026
"""

TARGETS = """# fictional targets
Example Labs
Sample|Sample Co
Nowhere Corp
"""


class WarmPaths(Offline):
    def setUp(self):
        super().setUp()
        self.conns = self.tmp / "Connections.csv"
        self.conns.write_text(CONNECTIONS, encoding="utf-8")
        self.targets = self.tmp / "targets.txt"
        self.targets.write_text(TARGETS, encoding="utf-8")

    def run_json(self, *extra):
        code, out = self.capture(warm_paths.main, [str(self.conns), str(self.targets), "--format", "json",
                                                   *extra])
        self.assertEqual(code, 0)
        return out, {c["company"]: c for c in json.loads(out)}

    def test_matches_the_right_rows(self):
        _, rep = self.run_json()
        self.assertEqual(list(rep), ["Example Labs", "Sample", "Nowhere Corp"])
        ex = rep["Example Labs"]
        self.assertEqual(ex["first_degree_count"], 2)
        self.assertEqual([m["name"] for m in ex["matches"]], ["Person A", "Person B"])  # leader first
        self.assertEqual(ex["best_path"], "design_leader")
        self.assertEqual([m["name"] for m in ex["possible_matches_check"]], ["Person D"])
        self.assertEqual([m["name"] for m in rep["Sample"]["matches"]], ["Person C"])
        self.assertEqual(rep["Sample"]["best_path"], "recruiter")
        self.assertEqual(rep["Nowhere Corp"]["first_degree_count"], 0)
        self.assertEqual(rep["Nowhere Corp"]["best_path"], "none")
        names = {m["name"] for c in rep.values() for m in c["matches"] + c["possible_matches_check"]}
        self.assertNotIn("Person E", names)

    def test_emails_left_out_by_default(self):
        out, rep = self.run_json()
        self.assertNotIn("@example.com", out)
        for c in rep.values():
            for m in c["matches"] + c["possible_matches_check"]:
                self.assertNotIn("email", m)
        for fmt in ("markdown", "csv"):
            code, text = self.capture(warm_paths.main, [str(self.conns), str(self.targets), "--format", fmt])
            self.assertNotIn("@example.com", text, fmt)

    def test_emails_only_on_request(self):
        out, rep = self.run_json("--include-email")
        self.assertEqual(rep["Example Labs"]["matches"][0]["email"], "person.a@example.com")

    def test_since_drops_older_connections(self):
        _, rep = self.run_json("--since", "2026-01-01")
        self.assertEqual([m["name"] for m in rep["Example Labs"]["matches"]], ["Person A"])


# ---------------------------------------------------------------- scan_postings.py

GH_BASE = "https://boards-api.greenhouse.io/v1/boards/exampleco"
EF_BASE = "https://jobs.example.net/api/apply/v2/jobs"
WD_API = "https://sample.wd1.myworkdayjobs.com/wday/cxs/sample/Careers"
WD_PATH = "/job/Sample-City/Senior-Motion-Designer_R100"

CANNED = {
    GH_BASE + "/jobs?content=true": {"jobs": [
        {"id": 1, "title": "Senior Motion Designer",
         "content": "&lt;p&gt;Hybrid: 3 days per week in the office. After Effects and Cinema 4D.&lt;/p&gt;",
         "location": {"name": "Example City"}, "first_published": "2026-11-02T10:00:00Z",
         "absolute_url": "https://example.com/jobs/1"},
        {"id": 2, "title": "Software Engineer, Animation Systems", "content": "",
         "location": {"name": "Example City"}, "first_published": "2026-11-02T10:00:00Z",
         "absolute_url": "https://example.com/jobs/2"},
        {"id": 3, "title": "Accountant", "content": "", "location": {"name": "Example City"},
         "absolute_url": "https://example.com/jobs/3"},
    ]},
    GH_BASE + "/jobs/1?pay_transparency=true": {"pay_input_ranges": [
        {"min_cents": 20000000, "max_cents": 26000000, "currency_type": "USD", "title": "Zone A"},
        {"min_cents": 18000000, "max_cents": 23000000, "currency_type": "USD", "title": "Zone B"}]},
    "https://api.ashbyhq.com/posting-api/job-board/sampleco?includeCompensation=true": {"jobs": [
        {"title": "Staff Motion Designer", "descriptionPlain": "This role is fully remote. Rive and Lottie.",
         "location": "Remote - US", "workplaceType": "Remote", "isRemote": True,
         "publishedAt": "2026-11-20T00:00:00.000Z", "jobUrl": "https://example.com/ashby/1",
         "compensation": {"compensationTierSummary": "$180K - $240K", "summaryComponents": [
             {"compensationType": "Salary", "minValue": 180000, "maxValue": 240000,
              "currencyCode": "USD", "interval": "1 YEAR"}]}}]},
    "https://api.lever.co/v0/postings/demo?mode=json": [
        {"text": "Motion Designer", "descriptionPlain": "Pay: $120,000 - $150,000 per year.",
         "lists": [], "additionalPlain": "", "categories": {"location": "Sample City"},
         "createdAt": 1767225600000, "hostedUrl": "https://example.com/lever/1", "workplaceType": "onsite"}],
    EF_BASE + "/77?domain=example.com": {
        "job_description": "<p>Range $95 - $130 per hour.</p>",
        "custom_JD": {"data_fields": {"posting_date": ["11-15-2026"]}}},
    WD_API + "/jobs": {"jobPostings": [
        {"title": "Senior Motion Designer", "externalPath": WD_PATH, "postedOn": "Posted 5 Days Ago",
         "locationsText": "Sample City"}]},
    WD_API + WD_PATH: {"jobPostingInfo": {"jobDescription": "<p>$150,000 to $190,000 annually.</p>",
                                          "startDate": "2026-12-01", "location": "Sample City"}},
}
EIGHTFOLD_SEARCH = {"positions": [
    {"id": 77, "name": "Animator, Brand", "location": "Remote, US", "work_location_option": "onsite",
     "t_create": 1764547200, "canonicalPositionUrl": "https://example.com/ef/77"}]}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Board(Offline):
    def setUp(self):
        super().setUp()
        self.calls = []

        def fake_urlopen(req, timeout=None):
            url = req.full_url if hasattr(req, "full_url") else req
            self.calls.append((url, req.data if hasattr(req, "data") else None))
            if url.startswith(EF_BASE + "?domain=example.com&query="):
                payload = EIGHTFOLD_SEARCH
            elif url in CANNED:
                payload = CANNED[url]
            else:
                raise OSError("no canned response for " + url)
            return FakeResponse(json.dumps(payload).encode("utf-8"))

        p = mock.patch("urllib.request.urlopen", side_effect=fake_urlopen)
        p.start()
        self.addCleanup(p.stop)
        self.title = scan_postings.TitleFilter(scan_postings.DEFAULT_TITLE, scan_postings.DEFAULT_EXCLUDE)
        self.terms = scan_postings.DEFAULT_TERMS

    def scan(self, spec):
        res = scan_postings.scan_board(scan_postings.parse_board(spec), self.title, self.terms)
        self.assertTrue(res["ok"], res["error"])
        return res

    def test_greenhouse(self):
        res = self.scan("greenhouse:exampleco")
        self.assertEqual(res["seen"], 3)
        self.assertEqual([r["title"] for r in res["records"]], ["Senior Motion Designer"])  # engineer dropped
        r = res["records"][0]
        self.assertEqual((r["pay_min"], r["pay_max"], r["pay_basis"]), (180000, 260000, "structured"))
        self.assertEqual((r["date"], r["date_kind"]), ("2026-11-02", "published"))
        self.assertIs(r["remote"], False)
        self.assertEqual(r["level_hint"], "Senior")
        self.assertIn("After Effects", r["terms"])
        self.assertIn("Cinema 4D", r["terms"])

    def test_ashby(self):
        r = self.scan("ashby:sampleco")["records"][0]
        self.assertEqual((r["pay_min"], r["pay_max"], r["pay_interval"]), (180000, 240000, "year"))
        self.assertIs(r["remote"], True)
        self.assertEqual(r["date"], "2026-11-20")
        self.assertEqual(r["level_hint"], "Staff")
        self.assertIn("Rive", r["terms"])

    def test_lever_parses_pay_from_text(self):
        r = self.scan("lever:demo")["records"][0]
        self.assertEqual((r["pay_min"], r["pay_max"], r["pay_basis"]), (120000, 150000, "parsed_text"))
        self.assertEqual((r["date"], r["date_kind"]), ("2026-01-01", "created"))
        self.assertIs(r["remote"], False)

    def test_eightfold_uses_public_posting_date_and_hourly_pay(self):
        res = self.scan("eightfold:jobs.example.net:example.com")
        self.assertEqual(len(res["records"]), 1)  # same id from every search query, merged once
        r = res["records"][0]
        self.assertEqual((r["date"], r["date_kind"]), ("2026-11-15", "posted"))
        self.assertEqual((r["pay_min"], r["pay_max"], r["pay_interval"]), (95, 130, "hour"))
        self.assertEqual(r["_pay_max_annual"], 130 * scan_postings.HOURS_PER_YEAR)
        self.assertIs(r["remote"], True)  # remote location text outranks the default-ish onsite option

    def test_workday_posts_search_and_reads_detail(self):
        r = self.scan("workday:sample:wd1:Careers")["records"][0]
        self.assertEqual((r["date"], r["date_kind"]), ("2026-12-01", "posted"))
        self.assertEqual((r["pay_min"], r["pay_max"]), (150000, 190000))
        self.assertEqual(r["url"], "https://sample.wd1.myworkdayjobs.com/Careers" + WD_PATH)
        posts = [json.loads(d) for u, d in self.calls if u == WD_API + "/jobs"]
        self.assertTrue(posts and all("searchText" in p for p in posts))

    def test_failing_board_is_reported_not_raised(self):
        res = scan_postings.scan_board(scan_postings.parse_board("greenhouse:missing"), self.title, self.terms)
        self.assertIs(res["ok"], False)
        self.assertIn("no canned response", res["error"])

    def test_main_filters_by_min_pay_and_writes_json(self):
        out = self.tmp / "run.json"
        code, _ = self.capture(scan_postings.main, ["--boards", "greenhouse:exampleco", "ashby:sampleco",
                                                    "lever:demo", "--min-pay", "250000",
                                                    "--format", "json", "--out", str(out)])
        self.assertEqual(code, 0)
        payload = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual([p["company"] for p in payload["postings"]], ["Exampleco"])
        self.assertEqual(len(payload["boards_ok"]), 3)
        self.assertEqual(payload["errors"], [])
        self.assertTrue(all(u.startswith("https://") for u, _ in self.calls))

    def test_pay_parser_needs_a_currency_marker(self):
        self.assertIsNone(scan_postings.parse_pay("Experience from 2020-2024 with a 401(k) plan"))
        p = scan_postings.parse_pay("Base pay $150-200k plus equity")
        self.assertEqual((p["min"], p["max"], p["currency"]), (150000, 200000, "USD"))


if __name__ == "__main__":
    unittest.main()
