"""design-taste scripts: usage log, pick linking, report, proposals, backup, evidence folder, taste notes.

Every test runs on temp folders: the evidence folder (DESIGN_TASTE_DIR), the profile folder
(DESIGN_TASTE_PROFILE_DIR), the backup folder (DESIGN_TASTE_BACKUP_DIR) and HOME. Nothing reads or
writes the real home folder. The check.mjs tests need Node and Google Chrome and skip without them.

Run: python3 -I plugins/mastertools-ui-design/tests/test_design_taste.py
"""
import contextlib, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "design-taste")
SCRIPTS = os.path.join(SKILL, "scripts")
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "design_taste")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"  # the path check.mjs spawns
MODULES = ("dt", "log_choice", "log_use", "usage_report", "propose_updates", "backup_decisions")
ENV_KEYS = ("HOME", "DESIGN_TASTE_DIR", "DESIGN_TASTE_PROFILE_DIR", "DESIGN_TASTE_BACKUP_DIR")

# A small filled-in profile for the tests. The shipped starter has no rule ids on purpose.
PROFILE = """# Taste profile (test)

## Build rules by job

### Every page
| Id | Build rule | Evidence | Confidence |
|---|---|---|---|
| A1 | One filled action per screen | test | high |
| A3 | Two type families at most | test | high |
| A5 | Quiet section labels | test | medium |
| F1 | Near-black text | test | high |
| F2 | Plain white page | test | high |
| U10 | Two-digit id | test | low |

### By job
| Id | Job | Build rule | Evidence | Confidence |
|---|---|---|---|---|
| H1 | Homepage | Large hero image | test | medium |
| H2 | Homepage | Short hero line | test | medium |
| D3 | Docs article | No evidence yet. | | |
"""


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = fn(*a)
    return res, buf.getvalue()


class TempEnv(unittest.TestCase):
    """Points every path the scripts use at temp folders and imports the scripts fresh."""

    profile_text = PROFILE

    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        self.home = tempfile.mkdtemp(prefix="dt-home-")
        self.dt = tempfile.mkdtemp(prefix="dt-test-")
        self.backups = tempfile.mkdtemp(prefix="dt-backups-")
        self.projects = [tempfile.mkdtemp(prefix="proj-") for _ in range(2)]
        os.environ["HOME"] = self.home
        os.environ["DESIGN_TASTE_DIR"] = self.dt
        os.environ["DESIGN_TASTE_BACKUP_DIR"] = self.backups
        os.environ.pop("DESIGN_TASTE_PROFILE_DIR", None)
        if self.profile_text is not None:
            self.profile = tempfile.mkdtemp(prefix="dt-profile-")
            with open(os.path.join(self.profile, "taste-profile.md"), "w", encoding="utf-8") as fh:
                fh.write(self.profile_text)
            os.environ["DESIGN_TASTE_PROFILE_DIR"] = self.profile
        else:
            self.profile = None
        if SCRIPTS not in sys.path:
            sys.path.insert(0, SCRIPTS)
        for m in MODULES:
            sys.modules.pop(m, None)
        import log_use, log_choice, usage_report, propose_updates
        self.log_use, self.log_choice, self.report, self.propose = log_use, log_choice, usage_report, propose_updates

    def tearDown(self):
        for d in [self.home, self.dt, self.backups, self.profile] + self.projects:
            if d:
                shutil.rmtree(d, ignore_errors=True)
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for m in MODULES:
            sys.modules.pop(m, None)

    def use(self, project, job="homepage", opts=("Fit:2:A1,H1:1", "Proven:1:F1,H2:2")):
        args = ["--job", job, "--device", "both", "--mode", "design", "--judge", "agent", "--checks", "pass",
                "--project-dir", project]
        for o in opts:
            args += ["--option", o]
        uid, _ = quiet(self.log_use.main, args)
        return uid

    def pick(self, uid, option, why=None, job="homepage", source="shown"):
        args = ["--use", uid, "--context", "marketing", "--job", job, "--attribute", "hero layout",
                "--picked", option, "--over", "the other", "--dial", "2", "--source", source]
        if source == "shown":
            args += ["--option", option]
        if why:
            args += ["--why", why]
        quiet(self.log_choice.main, args)

    def lines(self, name):
        path = os.path.join(self.dt, name)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh]


class UsageLog(TempEnv):
    def test_six_uses_six_valid_lines_and_report_reads_them(self):
        ids = [self.use(self.projects[i % 2]) for i in range(6)]
        rows = self.lines("usage.jsonl")
        self.assertEqual(len(rows), 6)
        self.assertEqual(len(set(ids)), 6)
        for r in rows:
            self.assertRegex(r["id"], r"^u-\d{14}-[0-9a-f]{4}$")
            self.assertRegex(r["project"], r"^[0-9a-f]{8}$")
            self.assertRegex(r["version"], r"^[0-9a-f]{8}$")
            self.assertNotIn(os.path.basename(self.projects[0]), json.dumps(r))  # no folder names
        a = self.report.analyze()
        self.assertEqual(a["uses"], 6)
        self.assertEqual(a["by_job"], {"homepage": 6})
        self.assertIn("Uses logged: 6", self.report.render(a))

    def test_refuses_email_link_and_unknown_rule(self):
        base = ["--job", "homepage", "--device", "desktop", "--mode", "design", "--judge", "self",
                "--project-dir", self.projects[0]]
        for bad in (["--checks", "sent to someone@example.com"], ["--asked", "see https://example.com"]):
            with self.assertRaises(SystemExit) as cm:
                quiet(self.log_use.main, base + ["--option", "Fit:2:A1:1"] + bad)
            self.assertIn("refused", str(cm.exception.code))
        with self.assertRaises(SystemExit) as cm:
            quiet(self.log_use.main, base + ["--option", "Fit:2:Z9:1"])
        self.assertIn("unknown rule", str(cm.exception.code))
        with self.assertRaises(SystemExit):  # not an id log_use.py prints
            quiet(self.log_choice.main, ["--use", "u-1", "--option", "A", "--context", "marketing", "--job", "homepage",
                                         "--attribute", "x", "--picked", "A", "--over", "B", "--dial", "2", "--source", "shown"])
        self.assertEqual(self.lines("usage.jsonl"), [])
        self.assertEqual(self.lines("decisions.jsonl"), [])

    def test_log_choice_refuses_client_content(self):
        base = ["--context", "marketing", "--job", "homepage", "--picked", "A", "--over", "B", "--dial", "2",
                "--source", "said"]
        for text in ("mail someone@example.com", "see www.example.com", "costs $40", "call +1 555 010 0199",
                     "x" * 161):
            with self.assertRaises(SystemExit) as cm:
                quiet(self.log_choice.main, base + ["--attribute", text])
            self.assertIn("refused", str(cm.exception.code))
        self.assertEqual(self.lines("decisions.jsonl"), [])
        _, out = quiet(self.log_choice.main, base + ["--attribute", "header weight", "--why", "calmer header"])
        self.assertIn("logged", out)
        rows = self.lines("decisions.jsonl")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["kind"], rows[0]["attribute"], rows[0]["why"]), ("real-work", "header weight", "calmer header"))

    def test_unreachable_folder_logs_nothing_and_does_not_fail(self):
        shutil.rmtree(self.dt)
        uid, out = quiet(self.log_use.main, ["--job", "homepage", "--device", "desktop", "--mode", "design", "--judge", "self",
                                             "--option", "Fit:2:A1:1", "--project-dir", self.projects[0]])
        self.assertIsNone(uid)
        self.assertIn("not logged", out)
        self.assertFalse(os.path.exists(self.dt))

    def test_log_choice_unreachable_folder(self):
        shutil.rmtree(self.dt)
        _, out = quiet(self.log_choice.main, ["--context", "marketing", "--job", "homepage", "--attribute", "x",
                                              "--picked", "A", "--over", "B", "--dial", "2", "--source", "shown"])
        self.assertIn("not logged", out)
        self.assertFalse(os.path.exists(self.dt))

    def test_picks_link_to_uses_and_judge_agreement_counts(self):
        u1, u2 = self.use(self.projects[0]), self.use(self.projects[1])
        self.pick(u1, "Fit")
        self.pick(u2, "Proven", why="calmer header")
        a = self.report.analyze()
        self.assertEqual(a["linked_picks"], 2)
        self.assertEqual([j["agree"] for j in a["judged"]], [True, False])
        self.assertEqual(a["rules"]["A1"]["taken"], 1)
        self.assertEqual(a["rules"]["A1"]["passed"], 1)
        self.assertEqual(a["rules"]["F1"]["taken"], 1)
        self.assertEqual(a["whys"], {u2: "calmer header"})

    def test_no_proposals_below_thresholds(self):
        u = self.use(self.projects[0])
        self.pick(u, "Proven")
        self.assertEqual(self.propose.propose(self.report.analyze()), [])
        _, out = quiet(self.propose.main)
        self.assertIn("No proposals", out)

    def test_review_rule_fires_at_threshold_and_not_one_project(self):
        # H1 passed over three times in one project: no proposal (needs two projects).
        for _ in range(3):
            self.pick(self.use(self.projects[0]), "Proven", why="too much hero")
        targets = [p["target"] for p in self.propose.propose(self.report.analyze())]
        self.assertNotIn("H1", targets)
        # Across two projects: H1 and A1 come up for review, with the user's words as evidence.
        self.pick(self.use(self.projects[1]), "Proven")
        props = {p["target"]: p for p in self.propose.propose(self.report.analyze())}
        self.assertIn("H1", props)
        self.assertIn("A1", props)
        self.assertIn("too much hero", props["H1"]["evidence"])
        self.assertNotIn("F1", props)  # taken every time

    def test_fill_row_and_judge_drift(self):
        for i in range(4):
            self.pick(self.use(self.projects[i % 2], job="docs-article", opts=("Fit:2:D3:1", "Proven:1:F1:2")),
                      "Fit", job="docs-article")
        targets = [p["target"] for p in self.propose.propose(self.report.analyze())]
        self.assertIn("D3", targets)
        self.assertNotIn("judge step in SKILL.md", targets)  # 4 judged uses, the window is 10
        for i in range(6):
            self.pick(self.use(self.projects[i % 2]), "Proven")
        props = self.propose.propose(self.report.analyze())
        drift = [p for p in props if p["kind"] == "judge drifting"]
        self.assertEqual(len(drift), 1)  # 4 agree of the last 10
        self.assertIn("4 of the last 10", drift[0]["evidence"])

    def test_correction_is_not_a_pick_and_not_counted_twice(self):
        u = self.use(self.projects[0], job="docs-article", opts=("Fit:2:D3:1", "Proven:1:F1:2"))
        self.pick(u, "Proven", job="docs-article")
        self.pick(u, "Fit", why="calmer header", job="docs-article", source="said")
        a = self.report.analyze()
        self.assertEqual([j["agree"] for j in a["judged"]], [False])  # still the real pick
        self.assertEqual(a["picks_by_job"].get("docs-article", 0) + a["said_by_job"].get("docs-article", 0), 1)

    def test_rule_on_every_option_is_not_scored(self):
        u = self.use(self.projects[0], opts=("Fit:2:A1,H1:1", "Proven:1:A1,F1:2"))
        self.pick(u, "Proven")
        rules = self.report.analyze()["rules"]
        self.assertNotIn("A1", rules)
        self.assertEqual(rules["H1"]["passed"], 1)

    def test_refuses_duplicate_ranks_and_labels(self):
        with self.assertRaises(SystemExit) as cm:
            self.use(self.projects[0], opts=("Fit:2:A1:1", "Proven:1:F1:1"))
        self.assertIn("ranks must be unique", str(cm.exception.code))
        with self.assertRaises(SystemExit) as cm:
            self.use(self.projects[0], opts=("Fit:2:A1:1", "Fit:1:F1:2"))
        self.assertIn("labels must be unique", str(cm.exception.code))
        self.assertEqual(self.lines("usage.jsonl"), [])

    def test_project_hash_is_salted_and_stable(self):
        self.use(self.projects[0])
        self.use(self.projects[0])
        rows = self.lines("usage.jsonl")
        self.assertEqual(rows[0]["project"], rows[1]["project"])
        unsalted = hashlib.sha256(os.path.realpath(self.projects[0]).encode()).hexdigest()[:8]
        self.assertNotEqual(rows[0]["project"], unsalted)
        self.assertTrue(os.path.isfile(os.path.join(self.dt, ".project-salt")))

    def test_backup_covers_usage_log_and_salt(self):
        import gzip
        uid = self.use(self.projects[0])
        self.pick(uid, "Fit")
        import backup_decisions
        quiet(backup_decisions.backup)
        newest = sorted(os.listdir(self.backups))[-1]
        with open(os.path.join(self.backups, newest), "rb") as fh:
            files = json.loads(gzip.decompress(fh.read()))["files"]
        for name in ("usage.jsonl", ".project-salt", "decisions.jsonl"):
            self.assertIn(name, files)
        self.assertEqual(len(os.listdir(os.path.join(self.dt, "backups"))), 1)
        self.assertEqual(quiet(backup_decisions.drill)[0], 0)
        self.pick(uid, "Proven")  # the live log moved on: the drill reports a change
        self.assertEqual(quiet(backup_decisions.drill)[0], 1)

    def test_rule_ids_take_spaces_or_commas(self):
        self.use(self.projects[0], opts=("Fit:2:A1 A3:1", "Proven:1:F1, F2:2", "Stretch:3:A1,A5:3"))
        rules = [o["rules"] for o in self.lines("usage.jsonl")[0]["options"]]
        self.assertEqual(rules, [["A1", "A3"], ["F1", "F2"], ["A1", "A5"]])

    def test_two_digit_rule_id_is_recognised(self):
        self.assertIn("U10", self.log_use.rule_ids())

    def test_stale_text_warns_and_still_logs(self):
        with open(os.path.join(SKILL, "VERSION"), encoding="utf-8") as fh:
            installed = fh.read().strip()
        base = ["--job", "settings-dashboard", "--device", "both", "--mode", "design", "--judge", "agent",
                "--option", "Fit:2:A1:1", "--project-dir", self.projects[0]]
        uid, out = quiet(self.log_use.main, base + ["--text", "0.6"])
        self.assertIn("stale text", out)
        self.assertIn(uid, out)
        _, out2 = quiet(self.log_use.main, base + ["--text", installed])
        self.assertNotIn("stale", out2)
        rows = self.lines("usage.jsonl")
        self.assertEqual([(r["text"], r["skill"]) for r in rows], [("0.6", installed), (installed, installed)])
        _, out3 = quiet(self.log_use.main, base + ["--text", " v" + installed])
        self.assertNotIn("stale", out3)
        with self.assertRaises(SystemExit):
            quiet(self.log_use.main, base + ["--text", "latest"])
        shutil.rmtree(self.dt)  # unreachable folder: nothing logged, warning still shown
        _, out4 = quiet(self.log_use.main, base + ["--text", "0.6"])
        self.assertIn("not logged", out4)
        self.assertIn("stale text", out4)


class StarterProfile(TempEnv):
    """With no profile anywhere, the scripts read the shipped starter, which has no rules yet."""

    profile_text = None

    def test_starter_has_no_rule_ids_and_rule_free_options_log(self):
        import dt
        self.assertEqual(dt.profile_dir(), SKILL)
        self.assertEqual(self.log_use.rule_ids(), set())
        uid = self.use(self.projects[0], opts=("Fit:2::1", "Proven:1::2"))
        self.assertRegex(uid, r"^u-\d{14}-[0-9a-f]{4}$")
        with self.assertRaises(SystemExit) as cm:
            self.use(self.projects[0], opts=("Fit:2:A1:1",))
        self.assertIn("unknown rule", str(cm.exception.code))

    def test_starter_has_no_empty_rows_to_fill(self):
        self.assertEqual(self.propose.empty_rows(), {})


class SkillText(unittest.TestCase):
    def test_version_file_matches_skill_text(self):
        with open(os.path.join(SKILL, "VERSION"), encoding="utf-8") as fh:
            installed = fh.read().strip()
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(re.search(r"^# Design taste \(v([\d.]+)", text, re.M).group(1), installed)
        self.assertIn(f"any number other than {installed}", text)
        self.assertIn(f"--text {installed}", text)

    def test_every_script_named_in_skill_text_exists(self):
        with open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8") as fh:
            text = fh.read()
        names = set(re.findall(r"scripts/([\w.-]+\.(?:py|mjs))", text))
        self.assertTrue(names)
        for name in sorted(names):
            self.assertTrue(os.path.isfile(os.path.join(SCRIPTS, name)), name)
        # Full plugin-root paths must resolve too, so a typo in the folder part can't slip through.
        paths = re.findall(r'\$\{CLAUDE_PLUGIN_ROOT\}/([^"` ]+)', text)
        self.assertTrue(paths)
        for p in paths:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, p)), p)


class EvidenceFolder(unittest.TestCase):
    """dt.py finds the folder from DESIGN_TASTE_DIR, then ~/.config/mastertools/design-taste.dir, then the default."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="dt-home-")
        self.addCleanup(shutil.rmtree, self.home, True)

    def env(self, **extra):
        e = {"HOME": self.home, "PATH": os.environ.get("PATH", "")}
        e.update(extra)
        return e

    def run_dt(self, **extra):
        code = "import sys; sys.path.insert(0, %r); import dt; print(dt.DT)" % SCRIPTS
        return subprocess.run([sys.executable, "-I", "-c", code], env=self.env(**extra),
                              capture_output=True, text=True).stdout.strip()

    def write_pointer(self, target):
        os.makedirs(os.path.join(self.home, ".config", "mastertools"), exist_ok=True)
        with open(os.path.join(self.home, ".config", "mastertools", "design-taste.dir"), "w") as f:
            f.write(target + "\n")

    def test_pointer_file_sets_the_folder(self):
        target = tempfile.mkdtemp(prefix="dt-target-")
        self.addCleanup(shutil.rmtree, target, True)
        self.write_pointer(target)
        self.assertEqual(self.run_dt(), target)

    def test_env_beats_pointer(self):
        self.write_pointer(os.path.join(self.home, "nowhere"))
        self.assertEqual(self.run_dt(DESIGN_TASTE_DIR=os.path.join(self.home, "from-env")),
                         os.path.join(self.home, "from-env"))

    def test_unset_uses_default_and_creates_it_on_first_log(self):
        default = os.path.join(self.home, ".config", "mastertools", "design-taste")
        self.assertEqual(os.path.realpath(self.run_dt()), os.path.realpath(default))
        self.assertFalse(os.path.exists(default))
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "log_choice.py"), "--context", "other",
                            "--job", "homepage", "--attribute", "x", "--picked", "A", "--over", "B", "--dial", "2",
                            "--source", "said"], env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(default, "decisions.jsonl")))

    def test_pointer_to_missing_folder_is_never_created(self):
        missing = os.path.join(self.home, "synced", "taste")
        self.write_pointer(missing)
        backups = os.path.join(self.home, "b")
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "backup_decisions.py")],
                           env=self.env(DESIGN_TASTE_BACKUP_DIR=backups), capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not reachable", r.stderr)
        r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "log_choice.py"), "--context", "other",
                            "--job", "homepage", "--attribute", "x", "--picked", "A", "--over", "B", "--dial", "2",
                            "--source", "said"], env=self.env(), capture_output=True, text=True)
        self.assertIn("not logged", r.stdout)
        self.assertFalse(os.path.exists(missing))
        self.assertFalse(os.path.exists(backups))


def node_major():
    """Major version of node on PATH, 0 when missing. check.mjs needs the global WebSocket (Node 22+)."""
    if not shutil.which("node"):
        return 0
    p = subprocess.run(["node", "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True)
    try:
        return int(p.stdout.strip() or 0)
    except ValueError:
        return 0


@unittest.skipUnless(os.path.exists(CHROME) and node_major() >= 22, "needs Google Chrome and Node 22 or later")
class TasteNotes(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="dt-home-")
        self.addCleanup(shutil.rmtree, self.home, True)
        # TMPDIR too, so any Chrome profile check.mjs leaves behind lands in the folder cleanup removes.
        self.env = dict(os.environ, HOME=self.home, TMPDIR=self.home)

    def run_check(self, page, mode="desktop"):
        p = subprocess.run(["node", os.path.join(SCRIPTS, "check.mjs"), os.path.join(FIXTURES, page), mode],
                           capture_output=True, text=True, timeout=60, env=self.env)
        return p.returncode, json.loads(p.stdout)

    def test_busy_page_raises_every_note(self):
        _, out = self.run_check("busy.html")
        notes = " ".join(out["taste"]["notes"])
        for key in ("type:", "calm:", "serif:", "chrome:"):
            self.assertIn(key, notes)

    def test_calm_page_raises_none_and_passes(self):
        code, out = self.run_check("calm.html", "ios")
        self.assertEqual(out["taste"]["notes"], [])
        self.assertTrue(out["pass"])
        self.assertEqual(code, 0)

    def test_svg_links_do_not_break_the_check(self):
        _, out = self.run_check("svg-link.html", "desktop")
        self.assertIn("taste", out)
        self.assertNotIn("error", out["taste"])
        self.assertTrue(out["pass"])

    def test_notes_never_change_pass(self):
        _, out = self.run_check("busy.html")
        self.assertEqual(out["pass"], not out["contrast_fails"] and not out["small_targets"] and not out["overflow_x"])

    def test_short_pointer_row_fails(self):
        # A div row with cursor: pointer is a tap target even without a button or role.
        code, out = self.run_check("pointer-rows.html", "ios")
        self.assertFalse(out["pass"])
        self.assertEqual(code, 1)
        self.assertEqual([t["el"][:7] for t in out["small_targets"]], ["Holiday"])  # the row, not its spans
        self.assertLess(out["small_targets"][0]["h"], 44)

    def test_pointer_edge_cases(self):
        # body cursor:pointer and a tabindex container must not hide short rows; hidden items don't count.
        code, out = self.run_check("pointer-edges.html", "ios")
        self.assertEqual(sorted(t["el"] for t in out["small_targets"]), ["Body row", "Main row"])
        self.assertEqual(code, 1)

    def test_tall_pointer_row_passes_and_its_children_are_not_targets(self):
        _, out = self.run_check("pointer-rows-ok.html", "ios")
        self.assertEqual(out["small_targets"], [])
        self.assertTrue(out["pass"])

    def test_page_with_no_tap_targets_warns(self):
        _, out = self.run_check("no-targets.html", "ios")
        self.assertEqual(out["targets_checked"], 0)
        self.assertIn("no tap targets", out["target_warning"])
        _, out = self.run_check("pointer-rows-ok.html", "ios")
        self.assertEqual(out["targets_checked"], 1)
        self.assertIsNone(out["target_warning"])

    def test_shot_and_parallel_runs(self):
        d = tempfile.mkdtemp(prefix="dt-shot-")
        self.addCleanup(shutil.rmtree, d, True)
        procs = [subprocess.Popen(["node", os.path.join(SCRIPTS, "check.mjs"), os.path.join(FIXTURES, f), "desktop",
                                   "--shot", os.path.join(d, f + ".png")], stdout=subprocess.PIPE, text=True, env=self.env)
                 for f in ("calm.html", "busy.html")]
        for p in procs:
            p.communicate(timeout=60)
        for f in ("calm.html", "busy.html"):
            with open(os.path.join(d, f + ".png"), "rb") as fh:
                self.assertEqual(fh.read(4), b"\x89PNG")


if __name__ == "__main__":
    unittest.main()
