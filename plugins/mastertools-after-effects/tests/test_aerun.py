"""aerun.py, the after-effects-engineering skill's default AE runner, tested on stubs only.

AERUN_TEST moves the lock, slot, stop flag, logs and Sentry folder into a temp dir and takes pgrep, ps and osascript from
<dir>/bin, so no test reaches a real After Effects. The ES3 lint is a stub too (AE_ES3LINT); qc_gate.py is the skill's own.
HOME points at a temp folder for every run. No network.
Run: python3 -I -m unittest discover -s plugins/mastertools-after-effects/tests -p 'test_aerun.py'
"""
import importlib.util, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "after-effects-engineering", "scripts")
AERUN = os.path.join(SCRIPTS, "aerun.py")

OSA_STUB = r'''#!/usr/bin/env python3
import os, sys, time
import glob
held = sorted(os.path.basename(x) for x in glob.glob(os.path.join(os.environ["AERUN_TEST"], "ae_busy_*.lock")))
open(os.environ["STUB_MARK"], "a").write("osascript called; locks held: %s\n" % " ".join(held))
mode = os.environ.get("STUB_MODE", "ok")
log = os.environ["STUB_LOG"]
if mode in ("ok", "rc1", "dialog"): open(log, "w").write("step one\nEND ok\n")
if mode == "noend": open(log, "w").write("step one\n")
if mode == "dialog":
    def s(x):
        b = x.encode(); return bytes([0xa0 | len(b)]) + b if len(b) < 32 else bytes([0xd9, len(b)]) + b
    now = time.time()
    t = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)) + ".%06dZ" % int((now % 1) * 1e6)
    crumb = bytes([0x83]) + s("timestamp") + s(t) + s("message") + s("Up_DlgShow") + s("category") + s("ui")
    open(os.environ["STUB_CRUMB"], "ab").write(crumb)
print("SENT")
sys.exit(1 if mode == "rc1" else 0)
'''


class AerunStubs(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp(prefix="aerun-test-")
        b = os.path.join(self.t, "bin"); os.makedirs(b)
        self.write(os.path.join(b, "pgrep"), "#!/bin/sh\necho \"$2\" >> \"$AERUN_TEST/pgrep_args.txt\"\n"
                   "[ -f \"$STUB_DOWN\" ] && exit 1\necho 4242\n", 0o755)
        self.write(os.path.join(b, "ps"), "#!/bin/sh\necho 05:00\n", 0o755)
        self.write(os.path.join(b, "osascript"), OSA_STUB, 0o755)
        self.lint = os.path.join(self.t, "es3lint.sh")
        self.write(self.lint, "#!/bin/sh\necho ALL CLEAN\n", 0o755)
        run = os.path.join(self.t, "sentry", "s1.run"); os.makedirs(run)
        self.write(os.path.join(run, "session.json"), '{"started": "2026-11-01T00:00:00Z"}')
        self.crumb = os.path.join(run, "__sentry-breadcrumb1"); self.write(self.crumb, "")
        self.tool = os.path.join(self.t, "tool.jsx")
        self.write(self.tool, 'var f = new File("%LOG%");\nf.open("w");\nf.writeln("END ok");\nf.close();\n')
        self.mark = os.path.join(self.t, "osa_calls.txt")
        self.home = os.path.join(self.t, "home"); os.makedirs(self.home)

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    @staticmethod
    def write(p, txt, mode=None):
        with open(p, "w") as f: f.write(txt)
        if mode: os.chmod(p, mode)

    def run_aerun(self, *args, mode="ok", down=False, lint=True, lane=None):
        env = {k: v for k, v in os.environ.items() if k not in ("AE_G3_SINCE", "AE_QC_GATE", "AE_LANE", "AE_ES3LINT", "AERUN_KITS", "AERUN_KIT")}
        env.update(HOME=self.home, AERUN_TEST=self.t, STUB_MARK=self.mark, STUB_MODE=mode, STUB_CRUMB=self.crumb,
                   STUB_LOG=os.path.join(self.t, "ae_%s_tool.txt" % (args[1] if len(args) > 1 and args[0] == "--app" else "beta")), STUB_DOWN=os.path.join(self.t, "down" if down else "nofile"))
        if down: self.write(os.path.join(self.t, "down"), "")
        if lane: env["AE_LANE"] = lane
        if lint: env["AE_ES3LINT"] = self.lint
        else: env["AE_ES3LINT"] = os.path.join(self.t, "missing_es3lint.sh")
        r = subprocess.run([sys.executable, "-I", AERUN] + list(args), capture_output=True, text=True, env=env, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def sent(self):
        return os.path.isfile(self.mark)

    def test_no_args_prints_usage(self):
        rc, out = self.run_aerun()
        self.assertEqual(rc, 2); self.assertIn("aerun.py --app 2026|2027|beta", out)

    def test_gate_is_the_skills_own(self):
        rc, out = self.run_aerun("--gateinfo")
        self.assertEqual(rc, 0, out)
        self.assertIn(os.path.join(SCRIPTS, "qc_gate.py"), out)

    def test_beta_sentry_pinned_to_27(self):
        spec = importlib.util.spec_from_file_location("aerun_mod", AERUN); m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertIn("/27.0/SentryIO-db", m.SENTRY["beta"]); self.assertNotIn("*", m.SENTRY["beta"])

    def test_2027_sentry_pinned_to_its_own_27(self):
        # AE 2027 and the Beta are both 27.0, in different cache folders: 2027's must not read the Beta's breadcrumbs
        spec = importlib.util.spec_from_file_location("aerun_27", AERUN); m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertTrue(m.SENTRY["2027"].endswith("/Adobe/After Effects/27.0/SentryIO-db"), m.SENTRY["2027"])
        self.assertNotEqual(m.SENTRY["2027"], m.SENTRY["beta"]); self.assertNotIn("*", m.SENTRY["2027"])
        self.assertEqual(m.APPS["2027"], "/Applications/Adobe After Effects 2027/Adobe After Effects 2027.app")
        self.assertEqual(m.BINS["2027"], "After Effects")

    def test_2027_running_matches_its_full_path(self):
        rc, out = self.run_aerun("--app", "2027", "--running")
        self.assertEqual(rc, 0, out); self.assertIn("AE 2027 running, pid 4242", out)
        pat = open(os.path.join(self.t, "pgrep_args.txt")).read().strip()
        self.assertTrue(pat.startswith("^"), pat)
        self.assertIn(re.escape("/Applications/Adobe After Effects 2027/Adobe After Effects 2027.app/Contents/MacOS/After Effects"), pat)

    def test_2027_not_running_exits_5(self):
        rc, out = self.run_aerun("--app", "2027", "--running", down=True)
        self.assertEqual(rc, 5, out); self.assertIn("AE NOT RUNNING (2027)", out)
        rc, out = self.run_aerun("--app", "2027", self.tool, down=True)
        self.assertEqual(rc, 5, out); self.assertFalse(self.sent())

    def test_2027_call_holds_its_own_lock(self):
        rc, out = self.run_aerun("--app", "2027", self.tool, mode="ok")
        self.assertEqual(rc, 0, out); self.assertIn("END ok", out)
        self.assertIn("locks held: ae_busy_2027.lock\n", open(self.mark).read())
        self.assertFalse(os.path.exists(os.path.join(self.t, "ae_busy_2027.lock")))     # freed after the call

    def test_2027_dialog_stops_only_2027(self):
        rc, out = self.run_aerun("--app", "2027", self.tool, mode="dialog")
        self.assertEqual(rc, 6, out); self.assertIn("Up_DlgShow", out); self.assertIn("AE 2027", out)
        self.assertTrue(os.path.isfile(os.path.join(self.t, "ae_dialog_2027.stop")))
        self.assertFalse(os.path.exists(os.path.join(self.t, "ae_dialog_2026.stop")))
        os.remove(self.mark)
        rc, out = self.run_aerun("--app", "2027", self.tool, mode="ok")
        self.assertEqual(rc, 6, out); self.assertIn("STOP FLAG", out); self.assertFalse(self.sent())

    def test_2027_dialogs_launch_scan(self):
        rc, out = self.run_aerun("--app", "2027", "--dialogs", "launch")
        self.assertEqual(rc, 0, out); self.assertIn("G3 clean since launch", out)

    def test_2027_slot_is_its_own(self):
        rc, out = self.run_aerun("--app", "2027", "--slot", "take", "B", "30", "probe")
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.isfile(os.path.join(self.t, "ae_slot_2027")))
        self.assertFalse(os.path.exists(os.path.join(self.t, "ae_slot_2026")))
        rc, out = self.run_aerun("--app", "2027", self.tool, lane="A")
        self.assertEqual(rc, 4, out); self.assertIn("SLOT HELD by B", out); self.assertFalse(self.sent())
        rc, out = self.run_aerun("--app", "2026", self.tool, lane="A")              # 2026's slot is untouched by 2027's
        self.assertEqual(rc, 0, out); self.assertTrue(self.sent())
        rc, out = self.run_aerun("--app", "beta", "--slot", "show")
        self.assertEqual(rc, 2, out)
        rc, out = self.run_aerun("--app", "2027", "--slot", "free", "B")
        self.assertEqual(rc, 0, out); self.assertIn("slot freed", out)

    def test_unknown_app_names_2027(self):
        rc, out = self.run_aerun("--app", "2024", self.tool)
        self.assertEqual(rc, 2, out); self.assertIn("--app 2026, --app 2027 or --app beta is required", out)

    def test_sentry_prefers_locked_run(self):
        # aerender leaves a newer, empty, lockless .run folder; the live AE session is the one with a .run.lock beside it
        live = os.path.join(self.t, "sentry", "s1.run"); self.write(live + ".lock", "")
        os.makedirs(os.path.join(self.t, "sentry", "s2.run")); t = os.path.getmtime(live)
        os.utime(os.path.join(self.t, "sentry", "s2.run"), (t + 60, t + 60))
        old = os.environ.get("AERUN_TEST"); os.environ["AERUN_TEST"] = self.t
        try:
            spec = importlib.util.spec_from_file_location("aerun_lock", AERUN); m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            d, started = m.sentry_run("beta")
        finally:
            if old is None: os.environ.pop("AERUN_TEST", None)
            else: os.environ["AERUN_TEST"] = old
        self.assertEqual(d, live); self.assertEqual(started, "2026-11-01T00:00:00Z")

    def test_clean_call_exits_0(self):
        rc, out = self.run_aerun("--app", "beta", self.tool, mode="ok")
        self.assertEqual(rc, 0, out); self.assertTrue(self.sent()); self.assertIn("END ok", out)

    def test_ae_not_running_exits_5_and_sends_nothing(self):
        rc, out = self.run_aerun("--app", "beta", self.tool, down=True)
        self.assertEqual(rc, 5, out); self.assertIn("AE NOT RUNNING", out); self.assertFalse(self.sent())

    def test_no_end_line_exits_1(self):
        rc, out = self.run_aerun("--app", "beta", self.tool, mode="noend")
        self.assertEqual(rc, 1, out); self.assertIn("NO END LINE", out)

    def test_osascript_rc_exits_1(self):
        rc, out = self.run_aerun("--app", "beta", self.tool, mode="rc1")
        self.assertEqual(rc, 1, out); self.assertIn("OSASCRIPT rc 1", out)

    def test_dialog_after_send_exits_6_and_blocks_later_calls(self):
        rc, out = self.run_aerun("--app", "beta", self.tool, mode="dialog")
        self.assertEqual(rc, 6, out); self.assertIn("DIALOG", out); self.assertIn("Up_DlgShow", out)
        self.assertTrue(os.path.isfile(os.path.join(self.t, "ae_dialog_beta.stop")))
        os.remove(self.mark)
        rc, out = self.run_aerun("--app", "beta", self.tool, mode="ok")
        self.assertEqual(rc, 6, out); self.assertIn("STOP FLAG", out); self.assertFalse(self.sent())

    def test_missing_es3_lint_refuses(self):
        rc, out = self.run_aerun("--app", "beta", self.tool, lint=False)
        self.assertEqual(rc, 1, out); self.assertIn("ES3 LINT MISSING", out); self.assertFalse(self.sent())

    def test_unfilled_placeholder_refuses(self):
        self.write(self.tool, 'var f = new File("%LOG%");\nvar x = "%NAME%";\n')
        rc, out = self.run_aerun("--app", "beta", self.tool)
        self.assertEqual(rc, 2, out); self.assertIn("unfilled placeholders: NAME", out); self.assertFalse(self.sent())

    def test_no_home_paths(self):
        with open(AERUN, encoding="utf-8") as f: src = f.read()
        self.assertNotIn("/users/", src.lower(), "aerun.py names a home folder")

    def load_copy(self, with_gate):
        """aerun.py copied into a temp folder, with or without a qc_gate.py beside it, loaded as a module."""
        d = os.path.join(self.t, "copy"); os.makedirs(d, exist_ok=True)
        shutil.copy(AERUN, os.path.join(d, "aerun.py"))
        if with_gate: self.write(os.path.join(d, "qc_gate.py"), "# gate\n")
        spec = importlib.util.spec_from_file_location("aerun_copy", os.path.join(d, "aerun.py"))
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        return d, m

    def with_env(self, **kv):
        """set (value) or clear (None) environment variables for an in-process find_gate call; returns the undo dict."""
        old = {k: os.environ.get(k) for k in kv}
        for k, v in kv.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        return old

    def restore_env(self, old):
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

    def test_find_gate_prefers_its_own(self):
        other = os.path.join(self.t, "other_gate.py"); self.write(other, "# other\n")
        d, m = self.load_copy(with_gate=True)
        old = self.with_env(AE_QC_GATE=other, HOME=self.home)
        try: self.assertEqual(m.find_gate(), os.path.join(d, "qc_gate.py"))
        finally: self.restore_env(old)

    def test_find_gate_uses_env_when_no_own(self):
        other = os.path.join(self.t, "other_gate.py"); self.write(other, "# other\n")
        d, m = self.load_copy(with_gate=False)
        old = self.with_env(AE_QC_GATE=other, HOME=self.home)
        try:
            self.assertEqual(m.find_gate(), other)
            os.environ["AE_QC_GATE"] = os.path.join(self.t, "missing_gate.py")
            self.assertIsNone(m.find_gate())                       # named but missing: None, never a fallback
        finally: self.restore_env(old)

    def test_find_gate_searches_nowhere_else(self):
        # a gate planted under the temp HOME's skills folder, including the two layouts older runners
        # searched, must not be found
        for parts in (("x",), ("ae-extendscript",), ("synced", "a", "ae-extendscript")):
            planted = os.path.join(self.home, ".claude", "skills", *parts, "scripts"); os.makedirs(planted)
            self.write(os.path.join(planted, "qc_gate.py"), "# planted\n")
        d, m = self.load_copy(with_gate=False)
        old = self.with_env(AE_QC_GATE=None, HOME=self.home)
        try: self.assertIsNone(m.find_gate())
        finally: self.restore_env(old)
        self.assertFalse(hasattr(m, "GATE_GLOBS"))

    def test_gateinfo_missing_exits_1(self):
        d, m = self.load_copy(with_gate=False)
        env = {k: v for k, v in os.environ.items() if k != "AE_QC_GATE"}
        env.update(HOME=self.home, AERUN_TEST=self.t)
        r = subprocess.run([sys.executable, "-I", os.path.join(d, "aerun.py"), "--gateinfo"],
                           capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr); self.assertIn("QC GATE MISSING", r.stdout)


if __name__ == "__main__":
    unittest.main()
