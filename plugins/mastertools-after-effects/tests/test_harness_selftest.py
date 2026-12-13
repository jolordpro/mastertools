"""Runs assets/harness-selftest.js against assets/harness-template.js, the headless ExtendScript harness.

The harness is ES3 and uses JavaScriptCore's shell globals (print, readFile), so it runs under macOS jsc as shipped.
Node would need those globals added, which changes the files, so without jsc the test is skipped.
HOME points at a temp folder. No network, never touches After Effects.
Run: python3 -I -m unittest discover -s plugins/mastertools-after-effects/tests -p 'test_harness_selftest.py'
"""
import os, re, shutil, subprocess, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "skills", "after-effects-engineering", "assets")
TEMPLATE = os.path.join(ASSETS, "harness-template.js")
SELFTEST = os.path.join(ASSETS, "harness-selftest.js")
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
MIN_CHECKS = 48


def run_selftest(template, selftest):
    """The command in harness-selftest.js's header: one jsc -e program, ARG_SRC pointing at the template."""
    with open(template, encoding="utf-8") as f: tpl = f.read()
    with open(selftest, encoding="utf-8") as f: st = f.read()
    prog = "var ARG_SRC=%s; %s %s" % (repr_js(template), tpl, st)
    home = tempfile.mkdtemp(prefix="ae-harness-home-")
    try:
        env = dict(os.environ); env["HOME"] = home
        r = subprocess.run([JSC, "-e", prog], capture_output=True, text=True, env=env, timeout=120)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    return r.returncode, r.stdout + r.stderr


def repr_js(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


@unittest.skipUnless(os.path.isfile(JSC), "the harness runs under macOS JavaScriptCore (jsc)")
class HarnessSelftest(unittest.TestCase):
    def test_all_checks_pass(self):
        rc, out = run_selftest(TEMPLATE, SELFTEST)
        m = re.search(r"harness self-test: ALL (\d+) CHECKS PASSED", out)
        self.assertIsNotNone(m, out)
        self.assertGreaterEqual(int(m.group(1)), MIN_CHECKS, out)

    def test_selftest_catches_a_broken_copy_mock(self):
        # the old copy mock created a target from a missing source; the self-test must flag it
        with open(TEMPLATE, encoding="utf-8") as f: tpl = f.read()
        broken = re.sub(r"if \(FS\[this\.fsName\] === undefined\) \{[^}]*\}", "", tpl, count=1)
        self.assertNotEqual(broken, tpl, "copy guard not found in the template")
        d = tempfile.mkdtemp(prefix="ae-harness-broken-")
        try:
            p = os.path.join(d, "harness-template.js")
            with open(p, "w", encoding="utf-8") as f: f.write(broken)
            rc, out = run_selftest(p, SELFTEST)
        finally:
            shutil.rmtree(d, ignore_errors=True)
        self.assertIn("FAILED", out)
        self.assertIn("copy from a missing source returns false", out)


if __name__ == "__main__":
    unittest.main()
