"""The QC tools that ship with the after-effects-engineering skill, on tiny fixture files.

ae_dialog_lint.py: the dialog lint (alert(), app.quit, unguarded save, launching or locking AE from a shell script).
qc_gate.py: the load-time ES3 gate (JavaScriptCore parse plus pattern sweep; macOS only, skipped elsewhere).
qc.sh: the static panel and CEP gate (needs bash and node; skipped without them).
Each test runs the tool as a subprocess with HOME pointed at a temp folder. No network, never touches After Effects.
Run: python3 -I -m unittest discover -s plugins/mastertools-after-effects/tests -p 'test_qc_tools.py'
"""
import os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "after-effects-engineering", "scripts")
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
LINT = os.path.join(SCRIPTS, "ae_dialog_lint.py")
GATE = os.path.join(SCRIPTS, "qc_gate.py")
QCSH = os.path.join(SCRIPTS, "qc.sh")
AERUN = os.path.join(SCRIPTS, "aerun.py")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"


class TempHome(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="ae-qc-tools-")
        self.home = os.path.join(self.t, "home"); os.makedirs(self.home)

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def env(self):
        e = dict(os.environ); e["HOME"] = self.home
        return e

    def run_tool(self, argv):
        r = subprocess.run(argv, capture_output=True, text=True, env=self.env(), timeout=120)
        return r.returncode, r.stdout + r.stderr


class DialogLint(TempHome):
    def lint(self, name, txt):
        p = os.path.join(self.t, name)
        with open(p, "w") as f: f.write(txt)
        return self.run_tool([sys.executable, "-I", LINT, p])

    def test_alert_fixture_fails(self):
        rc, out = self.run_tool([sys.executable, "-I", LINT, os.path.join(FIXTURES, "alert.jsx")])
        self.assertEqual(rc, 1, out); self.assertIn(" J1:", out)

    def test_clean_fixture_passes(self):
        rc, out = self.run_tool([sys.executable, "-I", LINT, os.path.join(FIXTURES, "dialog_clean.jsx")])
        self.assertEqual(rc, 0, out); self.assertIn("LINT PASS 1 files", out)

    def test_plants_fail(self):
        plants = {"alert.jsx": ('function m() { alert("x"); }\nH.run("m", m);\n', "J1"),
                  "unwrapped.jsx": ('var comp = app.project.activeItem;\n', "J2"),
                  "quit.jsx": ('function m() { app.quit(); }\nH.run("m", m);\n', "J4"),
                  "save.jsx": ('function m(f) { app.project.save(f); }\nH.run("m", m);\n', "J5"),
                  "open.sh": ('open -a "After Effects" shot.aep\n', "S1"),
                  "tell.sh": ("osascript -e 'tell application \"After Effects\" to activate'\n", "S2"),
                  "lock.sh": ("chmod 444 shot.aep\n", "S3")}
        for name, (txt, rule) in plants.items():
            rc, out = self.lint(name, txt)
            self.assertEqual(rc, 1, name + ": " + out); self.assertIn(" %s:" % rule, out, name)

    def test_clean_shell_passes(self):
        rc, out = self.lint("clean.sh", 'open -g -a "After Effects" shot.aep\n')
        self.assertEqual(rc, 0, out)

    def test_missing_file_exits_2(self):
        rc, out = self.run_tool([sys.executable, "-I", LINT, os.path.join(self.t, "nope.jsx")])
        self.assertEqual(rc, 2, out)

    def test_runner_passes_its_own_lint(self):
        rc, out = self.run_tool([sys.executable, "-I", LINT, AERUN])
        self.assertEqual(rc, 0, out); self.assertTrue(re.search(r"LINT PASS 1 files", out))


@unittest.skipUnless(os.path.isfile(JSC), "qc_gate.py needs macOS JavaScriptCore (jsc)")
class QcGate(TempHome):
    def test_clean_fixture_passes(self):
        rc, out = self.run_tool([sys.executable, "-I", GATE, os.path.join(FIXTURES, "clean.jsx")])
        self.assertEqual(rc, 0, out); self.assertIn("1/1 file(s) passed", out)

    def test_es5_fixture_fails(self):
        rc, out = self.run_tool([sys.executable, "-I", GATE, os.path.join(FIXTURES, "es5_let.jsx")])
        self.assertEqual(rc, 1, out); self.assertIn("ES5 let/const", out)

    def test_reserved_member_fails(self):
        p = os.path.join(self.t, "member.jsx")
        with open(p, "w") as f: f.write("var o = {};\nvar x = o.default;\n")
        rc, out = self.run_tool([sys.executable, "-I", GATE, p])
        self.assertEqual(rc, 1, out); self.assertIn("reserved word as member access", out)


@unittest.skipUnless(shutil.which("bash") and shutil.which("node"), "qc.sh needs bash and node")
class QcSh(TempHome):
    def scan(self, *names):
        d = os.path.join(self.t, "scan"); os.makedirs(d)
        for n in names: shutil.copy(os.path.join(FIXTURES, n), d)
        return self.run_tool(["bash", QCSH, d])

    def test_clean_dir_passes(self):
        rc, out = self.scan("clean.jsx")
        self.assertEqual(rc, 0, out); self.assertIn("ALL STATIC CHECKS PASSED", out)

    def test_es5_dir_fails(self):
        rc, out = self.scan("clean.jsx", "es5_let.jsx")
        self.assertEqual(rc, 1, out); self.assertIn("ES5+ construct", out)

    def test_empty_dir_exits_2(self):
        d = os.path.join(self.t, "empty"); os.makedirs(d)
        rc, out = self.run_tool(["bash", QCSH, d])
        self.assertEqual(rc, 2, out); self.assertIn("nothing to check", out)


if __name__ == "__main__":
    unittest.main()
