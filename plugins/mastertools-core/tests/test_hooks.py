"""The core hooks: start-hook routing note, compaction notice, compaction guard, no-jq silence.

Every case runs in a temp HOME and TMPDIR with no network. Skips when bash or jq is missing.
Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "hooks")
START = os.path.join(HOOKS, "session-start.sh")
WATCH = os.path.join(HOOKS, "context-watch.sh")
GUARD = os.path.join(HOOKS, "compact-guard.sh")
LIB = os.path.join(HOOKS, "context-lib.sh")


@unittest.skipUnless(shutil.which("bash") and shutil.which("sh") and shutil.which("jq"), "bash, sh or jq missing")
class Hooks(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="core-hooks-"))
        self.home = os.path.join(self.d, "home")
        os.makedirs(os.path.join(self.home, ".claude"))
        self.tmp = os.path.join(self.d, "tmp")
        os.makedirs(self.tmp)
        self.work = os.path.join(self.d, "work")
        os.makedirs(self.work)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def env(self, **extra):
        e = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.home, "TMPDIR": self.tmp}
        e.update({k: v for k, v in extra.items() if v is not None})
        return e

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_hook(self, shell, script, payload, env=None):
        r = subprocess.run([shell, script], input=json.dumps(payload), capture_output=True, text=True,
                           env=env or self.env(), timeout=60)
        return r

    # --- session-start.sh: the routing note --------------------------------------------------
    def start(self, model="claude-sonnet-4-5", profile=None, config_dir=None, home_profile=None):
        if home_profile is not None:
            self.write(os.path.join(self.home, ".claude", "profile.md"), home_profile)
        env = self.env(CLAUDE_CONFIG_DIR=config_dir)
        if profile is not None:
            self.write(os.path.join(config_dir or os.path.join(self.home, ".claude"), "profile.md"), profile)
        payload = {"source": "startup", "cwd": os.path.join(self.d, "nonexistent-dir")}
        if model:
            payload["model"] = model
        r = self.run_hook("sh", START, payload, env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_routing_no_profile(self):
        self.assertEqual(self.start(), "")

    def test_routing_match(self):
        prof = "main_model: Sonnet for the whole thread.\n\n## Block: x\n~~~\nmain_model: opus\n~~~\n"
        self.assertEqual(self.start(profile=prof), "")

    def test_routing_mismatch(self):
        out = self.start(profile="main_model: Opus for the whole thread.\n")
        self.assertIn('Routing note: this session\'s main model is "claude-sonnet-4-5"', out)
        self.assertIn("Opus for the whole thread.", out)

    def test_routing_profile_without_main_model(self):
        self.assertEqual(self.start(profile="name: Sam\n"), "")

    def test_routing_config_dir_match(self):
        cfg = os.path.join(self.d, "cfg")
        out = self.start(profile="main_model: claude-sonnet\n", config_dir=cfg,
                         home_profile="main_model: Opus for the whole thread.\n")
        self.assertEqual(out, "")

    def test_routing_config_dir_mismatch(self):
        cfg = os.path.join(self.d, "cfg")
        out = self.start(model="claude-opus-4-5", profile="main_model: claude-sonnet\n", config_dir=cfg,
                         home_profile="main_model: Opus for the whole thread.\n")
        self.assertIn('main_model setting says: "claude-sonnet"', out)

    def test_routing_no_model_in_input(self):
        self.assertEqual(self.start(model=None, profile="main_model: Opus for the whole thread.\n"), "")

    def test_routing_new_family_needs_no_list_edit(self):
        self.assertEqual(self.start(model="claude-newfam-9", profile="main_model: Newfam for the whole thread\n"), "")
        out = self.start(model="claude-newfam-9", profile="main_model: Opus for the whole thread\n")
        self.assertIn('main model is "claude-newfam-9"', out)
        # The family comes from the session's model id, not a fixed list: a known family named later
        # in the line (Opus for reviews) is not the main model.
        self.assertEqual(self.start(model="claude-newfam-9",
                                    profile="main_model: Newfam for the whole thread, Opus for reviews\n"), "")

    def test_routing_general_wording_stays_quiet(self):
        self.assertEqual(self.start(model="claude-newfam-9",
                                    profile="main_model: One model for the whole thread: the strongest model the plan includes.\n"), "")

    def test_routing_older_id_and_bare_alias(self):
        self.assertEqual(self.start(model="claude-3-5-sonnet-20241022", profile="main_model: Sonnet\n"), "")
        self.assertEqual(self.start(model="opus", profile="main_model: Opus for the whole thread\n"), "")
        self.assertIn("Routing note", self.start(model="opus", profile="main_model: Sonnet\n"))

    # --- context-lib.sh: the compaction window ----------------------------------------------
    def window(self, **extra):
        r = subprocess.run(["bash", "-c", '. "$1"; compact_window', "x", LIB], capture_output=True, text=True,
                           env=self.env(**extra), timeout=60)
        return r.stdout.strip()

    def test_window_reads_claude_config_dir(self):
        cfg = os.path.join(self.d, "cfg")
        self.write(os.path.join(cfg, "settings.json"), json.dumps({"autoCompactWindow": 150000}))
        self.assertEqual(self.window(CLAUDE_CONFIG_DIR=cfg), "150000")

    def test_window_reads_home_without_config_dir(self):
        self.write(os.path.join(self.home, ".claude", "settings.json"), json.dumps({"autoCompactWindow": 250000}))
        self.assertEqual(self.window(), "250000")
        self.assertEqual(self.window(CLAUDE_CODE_AUTO_COMPACT_WINDOW="90000"), "90000")  # the env var wins

    # --- context-watch.sh: the "compaction is close" notice ----------------------------------
    def transcript(self, tokens):
        p = os.path.join(self.d, "t.jsonl")
        rec = {"message": {"usage": {"input_tokens": tokens, "cache_read_input_tokens": 0,
                                     "cache_creation_input_tokens": 0}}}
        self.write(p, json.dumps({"type": "user"}) + "\n" + json.dumps(rec) + "\n")
        return p

    def watch(self, tokens, session="s1"):
        payload = {"session_id": session, "transcript_path": self.transcript(tokens), "cwd": self.work}
        r = self.run_hook("bash", WATCH, payload, self.env(CLAUDE_CODE_AUTO_COMPACT_WINDOW="100000"))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_watch_quiet_below_the_line(self):
        self.assertEqual(self.watch(50000), "")

    def test_watch_speaks_once_past_85_percent(self):
        out = json.loads(self.watch(90000))
        self.assertIn("compaction is close", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.watch(91000), "")          # same band: once only
        out = json.loads(self.watch(130000))              # past the window: the next band speaks
        self.assertIn("past the compaction threshold", out["hookSpecificOutput"]["additionalContext"])

    # --- compact-guard.sh: postpones while the checkpoint says no ----------------------------
    def guard(self, trigger="auto"):
        payload = {"trigger": trigger, "cwd": self.work, "session_id": "s1", "transcript_path": self.transcript(1000)}
        return self.run_hook("bash", GUARD, payload, self.env(CLAUDE_CODE_AUTO_COMPACT_WINDOW="400000")).returncode

    def test_guard_postpones_while_no(self):
        self.write(os.path.join(self.work, "PROGRESS.md"), "## Now\n- step 3\nSafe to compact: no\n")
        self.assertEqual(self.guard(), 2)
        self.assertEqual(self.guard("manual"), 0)        # a manual /compact always runs

    def test_guard_allows_when_yes_or_missing(self):
        self.assertEqual(self.guard(), 0)
        self.write(os.path.join(self.work, "PROGRESS.md"), "## Now\nSafe to compact: yes\n")
        self.assertEqual(self.guard(), 0)

    def test_guard_lets_go_of_an_old_no(self):
        p = self.write(os.path.join(self.work, "PROGRESS.md"), "## Now\nSafe to compact: no\n")
        old = time.strftime("%Y%m%d%H%M", time.localtime(time.time() - 3 * 3600))
        subprocess.run(["touch", "-t", old, p], check=True)
        self.assertEqual(self.guard(), 0)

    # --- every hook is silent without jq -----------------------------------------------------
    def no_jq_path(self):
        """A PATH holding every tool on this one except jq."""
        b = os.path.join(self.d, "bin-no-jq")
        os.makedirs(b)
        for folder in os.environ.get("PATH", "/usr/bin:/bin").split(os.pathsep):
            if not os.path.isdir(folder):
                continue
            for name in os.listdir(folder):
                dest = os.path.join(b, name)
                if name == "jq" or os.path.lexists(dest):
                    continue
                os.symlink(os.path.join(folder, name), dest)
        return b

    def test_hooks_silent_without_jq(self):
        path = self.no_jq_path()
        self.assertIsNone(shutil.which("jq", path=path))
        self.write(os.path.join(self.home, ".claude", "profile.md"), "main_model: Opus\n")
        self.write(os.path.join(self.work, "PROGRESS.md"), "## Now\nSafe to compact: no\n")
        env = self.env(PATH=path, CLAUDE_CODE_AUTO_COMPACT_WINDOW="100000", CLAUDE_PLUGIN_ROOT=ROOT)
        cases = (("sh", START, {"source": "compact", "cwd": self.work, "model": "claude-sonnet-4-5"}),
                 ("bash", WATCH, {"session_id": "s1", "transcript_path": self.transcript(99000), "cwd": self.work}),
                 ("bash", GUARD, {"trigger": "auto", "cwd": self.work, "session_id": "s1",
                                  "transcript_path": self.transcript(1000)}))
        for shell, script, payload in cases:
            r = self.run_hook(shell, script, payload, env)
            self.assertEqual((r.returncode, r.stdout), (0, ""), os.path.basename(script))


if __name__ == "__main__":
    unittest.main()
