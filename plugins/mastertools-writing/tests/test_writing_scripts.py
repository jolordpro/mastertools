"""Writing scripts: copywriting's check_copy.py and tighten's tighten.py.

check_copy flags banned words and "was X-ed by" passive voice and passes clean copy.
tighten.py metrics gives fixed counts on a fixed paragraph; its ledger writes only where it is told,
here a temp folder (--ledger, TIGHTEN_LEDGER, or the working folder's .ledger/). Nothing touches HOME.

Run: python3 -I plugins/mastertools-writing/tests/test_writing_scripts.py
"""
import csv, importlib.util, json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHECK_COPY = os.path.join(ROOT, "skills", "copywriting", "scripts", "check_copy.py")
TIGHTEN = os.path.join(ROOT, "skills", "tighten", "scripts", "tighten.py")
BANNED = os.path.join(ROOT, "skills", "tighten", "references", "banned-words.md")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


check_copy = load("check_copy", CHECK_COPY)
tighten = load("tighten", TIGHTEN)

CLEAN = ("Coffee roasted on the morning it ships. Each bag carries the farm, the altitude and the roast date. "
         "Brew it within two weeks and taste the difference.")

# One sentence per list in check_copy: (word, the check that must fail).
BANNED_SAMPLES = [
    ("leverage", "Corporate filler"),
    ("seamlessly", "Corporate filler"),
    ("revolutionary", "Hype words"),
    ("cutting-edge", "Hype words"),
    ("delve", "AI vocabulary"),
    ("tapestry", "AI vocabulary"),
    ("look no further", "Ad-speak"),
]

PARAGRAPH = ("The report was written by the team in order to explain the plan. It is really very short. "
             "Perhaps the plan is good — the numbers look fine.\n\n"
             "Ship it on time, and leverage the game-changer.\n")


class TempHome(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="writing-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)

    def env(self, **extra):
        e = {"HOME": self.home, "PATH": os.environ.get("PATH", "")}
        e.update(extra)
        return e

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path


class CheckCopy(TempHome):
    def results(self, text, **kw):
        rep = check_copy.check(text, **kw)
        return rep, {r["check"]: r for r in rep["results"]}

    def test_each_banned_word_fails(self):
        for word, name in BANNED_SAMPLES:
            with self.subTest(word=word):
                rep, by = self.results("Roasters %s the beans every morning." % word)
                self.assertIn(name, by)
                self.assertEqual(by[name]["level"], "FAIL")
                self.assertIn(word, by[name]["detail"])
                self.assertGreaterEqual(rep["fails"], 1)

    def test_passive_voice_is_flagged(self):
        _, by = self.results("The beans were roasted by hand. The bags were packed by the crew.")
        self.assertIn("Passive voice", by)
        self.assertEqual(by["Passive voice"]["level"], "WARN")
        self.assertIn("2 ", by["Passive voice"]["detail"])

    def test_clean_copy_passes(self):
        rep, by = self.results(CLEAN)
        self.assertEqual(rep["fails"], 0)
        self.assertEqual(rep["warns"], 0)
        self.assertEqual(by, {})

    def test_cli_exit_codes(self):
        clean = self.write("clean.md", CLEAN)
        bad = self.write("bad.md", "Roasters leverage the beans every morning.")
        ok = subprocess.run([sys.executable, "-I", CHECK_COPY, clean], env=self.env(), capture_output=True, text=True)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertIn("PASS", ok.stdout)
        fail = subprocess.run([sys.executable, "-I", CHECK_COPY, bad, "--json"], env=self.env(), capture_output=True, text=True)
        self.assertEqual(fail.returncode, 1)
        self.assertEqual(json.loads(fail.stdout)["fails"], 1)

    def test_house_style_and_allow_address(self):
        text = "Your mornings start with our coffee."
        _, by = self.results(text)
        self.assertIn("Direct address", by)
        _, by = self.results(text, allow_address=True)
        self.assertNotIn("Direct address", by)


class TightenMetrics(TempHome):
    def test_fixed_paragraph_counts(self):
        m = tighten.compute_metrics(PARAGRAPH, banned=tighten._load_banned(BANNED))
        expected = {
            "words": 36, "sentences": 4, "paragraphs": 2, "avg_sentence_len": 9, "max_sentence_len": 13,
            "sentence_len_stdev": 2.8, "long_sentences_over_30": 0, "hedges": 1, "hedge_hits": ["perhaps"],
            "fillers": 3, "filler_hits": ["in order to", "really", "very"], "passive_approx": 1,
            "em_dashes_total": 1, "em_dashes_max_per_paragraph": 1,
            "banned_hits": ["game-changer", "leverage"], "banned_count": 2,
        }
        for key, value in expected.items():
            self.assertEqual(m[key], value, key)
        self.assertEqual(m["reading_grade_fk_approx"], 3.3)

    def test_no_banned_file_means_no_banned_hits(self):
        m = tighten.compute_metrics(PARAGRAPH)
        self.assertEqual(m["banned_count"], 0)
        self.assertEqual(tighten._load_banned(os.path.join(self.tmp, "missing.txt")), (set(), []))

    def test_cli_metrics_json(self):
        path = self.write("p.txt", PARAGRAPH)
        r = subprocess.run([sys.executable, "-I", TIGHTEN, "metrics", "--file", path, "--banned", BANNED],
                           env=self.env(), cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        m = json.loads(r.stdout)
        self.assertEqual((m["words"], m["banned_count"]), (36, 2))


class TightenLedger(TempHome):
    LOG = ["log", "--piece", "=welcome email", "--pass-no", "1", "--profile", "email", "--intensity", "medium",
           "--words-before", "240", "--words-after", "150", "--notes", "+first pass"]

    def run_tighten(self, args, **env):
        work = os.path.join(self.tmp, "work")
        os.makedirs(work, exist_ok=True)
        return subprocess.run([sys.executable, "-I", TIGHTEN] + args, env=self.env(**env), cwd=work,
                              capture_output=True, text=True)

    def rows(self, path):
        with open(path, newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def assert_home_untouched(self):
        self.assertEqual(os.listdir(self.home), [])

    def test_ledger_flag_writes_only_there_and_defuses_formulas(self):
        ledger = os.path.join(self.tmp, "ledgers", "passes.csv")
        r = self.run_tighten(self.LOG + ["--ledger", ledger])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.run_tighten(self.LOG + ["--ledger", ledger, "--pass-no", "2"])
        rows = self.rows(ledger)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["piece"], "'=welcome email")  # no spreadsheet formula
        self.assertEqual(rows[0]["notes"], "'+first pass")
        self.assertEqual(rows[0]["schema_version"], tighten.SCHEMA_VERSION)
        self.assertEqual([r["pass_no"] for r in rows], ["1", "2"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "work", ".ledger")))
        self.assert_home_untouched()

    def test_env_ledger_and_default_in_working_folder(self):
        env_ledger = os.path.join(self.tmp, "env.csv")
        self.run_tighten(self.LOG, TIGHTEN_LEDGER=env_ledger)
        self.assertEqual(len(self.rows(env_ledger)), 1)
        self.run_tighten(self.LOG)
        default = os.path.join(self.tmp, "work", ".ledger", "tighten-passes.csv")
        self.assertEqual(len(self.rows(default)), 1)
        self.assert_home_untouched()

    def test_init_writes_header_once(self):
        ledger = os.path.join(self.tmp, "init.csv")
        self.assertIn("created", self.run_tighten(["init", "--ledger", ledger]).stdout)
        self.assertIn("already exists", self.run_tighten(["init", "--ledger", ledger]).stdout)
        with open(ledger, encoding="utf-8") as fh:
            self.assertEqual(fh.read().strip(), ",".join(tighten.LEDGER_HEADER))
        self.assert_home_untouched()


if __name__ == "__main__":
    unittest.main()
