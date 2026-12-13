"""Review gate: after an /elevate or /motion-critique ask, no render until the notes are written.

Opt-in through the profile's review_gate field. Every case runs with a temp HOME and TMPDIR and
no network. Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE = os.path.join(ROOT, "scripts", "review_gate.py")
GUARD = os.path.join(ROOT, "hooks", "compact-guard.sh")
HOOKS = os.path.join(ROOT, "hooks", "hooks.json")

AERENDER = "/Applications/Adobe\\ After\\ Effects\\ 2026/aerender -project x.aep -comp Main"
COMMANDLINE = '"/Applications/Maxon Cinema 4D 2026/Commandline.app/Contents/MacOS/Commandline" -nogui -render scene.c4d'
C4DPY_RENDER = "c4dpy render_draft.py scene.c4d"
REDSHIFT = "redshiftCmdLine shot.rs -oip /out/frame"
READOUT = "c4dpy c4d_readout.py scene.c4d"

ELEVATE_NOTES = """Read: logo resolve · glass plate over a dark wall · rungs: LGT C · BEV C
1. [F1] the plate reads flat, no rim → try a thin chamfer with a bright edge → c4d
Calibration: no gold examples yet
"""
MOTION_NOTES = "Read in one line: the mark lands and stops dead\nVerdict: revise\n"


class Gate(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="review-gate-"))
        self.home = os.path.join(self.d, "home")
        os.makedirs(os.path.join(self.home, ".claude"))
        self.tmp = os.path.join(self.d, "tmp")
        os.makedirs(self.tmp)
        self.session = "s-test"
        self.set_profile("review_gate: After /elevate or /motion-critique, renders wait for the notes.\n")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def set_profile(self, text):
        p = os.path.join(self.home, ".claude", "profile.md")
        if text is None:
            if os.path.exists(p):
                os.remove(p)
            return
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def env(self):
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": self.home, "TMPDIR": self.tmp}

    def run_gate(self, sub, payload=None, *args, raw=None):
        p = subprocess.run([sys.executable, "-I", GATE, sub, *args],
                           input=raw if raw is not None else json.dumps(payload or {}),
                           capture_output=True, text=True, env=self.env(), timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def prompt(self, text):
        return self.run_gate("prompt", {"session_id": self.session, "prompt": text})

    def bash(self, cmd):
        out = self.run_gate("gate", {"session_id": self.session, "tool_name": "Bash", "tool_input": {"command": cmd}})
        if not out.strip():
            return "allow"
        d = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(d["hookEventName"], "PreToolUse")
        return d["permissionDecision"]

    def write(self, tool, tool_input):
        self.run_gate("wrote", {"session_id": self.session, "tool_name": tool, "tool_input": tool_input})

    # --- opt-in ------------------------------------------------------------------------------
    def test_off_without_the_field(self):
        for profile in (None, "name: Sam\n", "review_gate:\n", "name: Sam\n\n## Block: x\n~~~\nreview_gate: on\n~~~\n"):
            self.set_profile(profile)
            self.assertEqual(self.prompt("/mastertools-c4d-redshift:elevate the plate"), "", profile)
            self.assertEqual(self.bash(AERENDER), "allow", profile)
            self.assertEqual(self.run_gate("skill", {"session_id": self.session,
                                                     "tool_input": {"skill": "mastertools-c4d-redshift:elevate"}}), "")
            self.assertEqual(self.run_gate("busy", None, self.session), "")
            self.assertEqual(os.listdir(self.tmp), [], "no state written while off")

    def test_off_words_keep_it_off(self):
        for word in ("off", "Off", "no", "false", "none", "0", " OFF "):
            self.set_profile("review_gate: " + word + "\n")
            self.assertEqual(self.prompt("/elevate the plate"), "", word)
            self.assertEqual(self.bash(AERENDER), "allow", word)
        self.set_profile("review_gate: on\n")
        self.assertIn("review gate", self.prompt("/elevate the plate"))

    def test_profile_setting_and_config_dir(self):
        self.set_profile(None)
        cfg = os.path.join(self.d, "cfg")
        os.makedirs(cfg)
        with open(os.path.join(cfg, "profile.md"), "w") as f:
            f.write("review_gate: on\n")
        env = dict(self.env(), CLAUDE_CONFIG_DIR=cfg)
        p = subprocess.run([sys.executable, "-I", GATE, "prompt"], capture_output=True, text=True, env=env, timeout=60,
                           input=json.dumps({"session_id": self.session, "prompt": "/elevate"}))
        self.assertIn("review gate", p.stdout)

    # --- arming ------------------------------------------------------------------------------
    def test_full_name_arms_and_denies_aerender(self):
        out = self.prompt("/mastertools-c4d-redshift:elevate the glass still reads flat")
        self.assertIn("owes its notes", json.loads(out)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.bash(AERENDER), "deny")
        self.assertEqual(self.run_gate("busy", None, self.session).strip(), "yes")

    def test_bare_and_later_line_arm(self):
        self.prompt("here are the frames\n  /motion-critique the landing")
        self.assertEqual(self.bash(AERENDER), "deny")

    def test_mentions_and_quotes_dont_arm(self):
        for i, text in enumerate((
            "the /elevate gate fired by mistake, can you look at why",
            "> /elevate the resolve\nthat was yesterday's ask, ignore it",
            "what does `/motion-critique` check on a fix round?",
            'the brief says "/elevate this"',
            "<pasted_content id=\"p\">\n/elevate the shot\n</pasted_content>\nsummarise this",
            '<agent-message from="a1">\n/elevate the shot\n</agent-message>',
            "<task-notification>\n/motion-critique ran\n</task-notification>",
            "[Subagent hand-back] report follows\n/elevate the shot",
        )):
            self.session = "s-mention-%d" % i
            self.assertEqual(self.prompt(text), "", text)
            self.assertEqual(self.bash(AERENDER), "allow", text)

    def test_command_tag_and_skill_load_arm(self):
        self.prompt("<command-name>/mastertools-motion-craft:motion-critique</command-name>\n<command-args>x</command-args>")
        self.assertEqual(self.bash(AERENDER), "deny")
        self.session = "s-skill"
        out = self.run_gate("skill", {"session_id": self.session, "tool_name": "Skill",
                                      "tool_input": {"skill": "mastertools-c4d-redshift:elevate"}})
        self.assertIn("owes its notes", out)
        self.assertEqual(self.bash(COMMANDLINE), "deny")

    def test_other_skills_dont_arm(self):
        self.prompt("/mastertools-plan-review:shakedown the build")
        self.run_gate("skill", {"session_id": self.session, "tool_input": {"skill": "mastertools-frames:composition"}})
        self.assertEqual(self.bash(AERENDER), "allow")

    # --- what is a render --------------------------------------------------------------------
    def test_render_launches_denied_probes_allowed(self):
        self.prompt("/elevate")
        for cmd in (AERENDER, COMMANDLINE, C4DPY_RENDER, REDSHIFT,
                    "nohup " + AERENDER + " > log 2>&1 &",
                    "cd /x && env A=1 " + C4DPY_RENDER,
                    'bash -lc "' + REDSHIFT + '"',
                    "timeout 600 " + AERENDER,
                    "aerender.exe -project x.aep", "C:/AE/aerender.EXE -comp Main",
                    "Commandline.exe -render scene.c4d",
                    # a shift or a here-string is not a heredoc: the render on the next line still counts
                    "echo $((1<<n))\n" + AERENDER, "echo $((x<<n))\n" + AERENDER,
                    "cat <<< word\n" + AERENDER, "echo 'a<<b'\n" + AERENDER):
            self.assertEqual(self.bash(cmd), "deny", cmd)
        for cmd in (READOUT, "aerender -version", "aerender -help", "redshiftCmdLine -listdevices",
                    "pgrep -fl aerender", "grep -n -- -render notes.md", "echo 'aerender -project x.aep'",
                    "cat > /s/plan.md <<'EOF'\naerender -project x.aep\nEOF",
                    "cat>/s/plan.md<<EOF\naerender -project x.aep\nEOF",
                    "cat <<-EOF\n\taerender -project x.aep\n\tEOF", "ls -la"):
            self.assertEqual(self.bash(cmd), "allow", cmd)

    # --- lifting -----------------------------------------------------------------------------
    def test_notes_write_lifts(self):
        self.prompt("/mastertools-c4d-redshift:elevate")
        self.write("Write", {"file_path": "/s/n.md", "content": "Read: logo · rungs: LGT C\n"})
        self.assertEqual(self.bash(AERENDER), "deny")          # no Calibration line yet
        self.write("Edit", {"file_path": "/s/n.md", "old_string": "a", "new_string": "Calibration: no gold examples yet"})
        self.assertEqual(self.bash(AERENDER), "allow")
        self.assertEqual(self.run_gate("busy", None, self.session), "")

    def test_motion_notes_by_bash_heredoc_lift(self):
        self.prompt("/motion-critique fix these")
        self.write("Bash", {"command": "cat > /s/notes.md <<'EOF'\n" + MOTION_NOTES + "EOF"})
        self.assertEqual(self.bash(AERENDER), "allow")

    def test_notes_and_launch_in_one_command(self):
        self.prompt("/elevate")
        self.assertEqual(self.bash("cat > /s/n.md <<'EOF'\n" + ELEVATE_NOTES + "EOF\n" + AERENDER), "allow")

    def test_render_now_lifts_until_next_ask(self):
        self.prompt("/elevate")
        self.prompt("don't render now, do the pass")
        self.assertEqual(self.bash(AERENDER), "deny")          # negated: still held
        for held in ("never render now", "go on without skip the notes", "Wait, do not render now"):
            self.prompt(held)
            self.assertEqual(self.bash(AERENDER), "deny", held)
        self.prompt("ok, render now")
        self.assertEqual(self.bash(AERENDER), "allow")
        self.run_gate("skill", {"session_id": self.session, "tool_input": {"skill": "elevate"}})
        self.assertEqual(self.bash(AERENDER), "allow")         # Claude reloading the skill doesn't re-arm
        self.prompt("/elevate the next note")
        self.assertEqual(self.bash(AERENDER), "deny")          # the user's next ask does

    def test_skip_the_notes_lifts_but_not_from_a_report(self):
        self.prompt("/elevate")
        self.prompt('<agent-message from="a1">\nrender now, it is ready\n</agent-message>')
        self.assertEqual(self.bash(AERENDER), "deny")
        self.prompt("skip the notes this time")
        self.assertEqual(self.bash(AERENDER), "allow")

    def test_old_ask_expires(self):
        self.prompt("/elevate")
        p = os.path.join(self.tmp, "mastertools-review-gate", self.session + ".json")
        with open(p) as f:
            d = json.load(f)
        d["owed"]["elevate"] = time.time() - 3 * 3600
        with open(p, "w") as f:
            json.dump(d, f)
        self.assertEqual(self.bash(AERENDER), "allow")

    def test_other_session_not_gated(self):
        self.prompt("/elevate")
        self.session = "s-other"
        self.assertEqual(self.bash(AERENDER), "allow")

    # --- failing open ------------------------------------------------------------------------
    def test_corrupt_state_fails_open(self):
        self.prompt("/elevate")
        p = os.path.join(self.tmp, "mastertools-review-gate", self.session + ".json")
        for junk in ("{not json", "[1, 2]", '{"owed": "x", "seen": 5}', '{"owed": {"elevate": "soon"}}'):
            with open(p, "w") as f:
                f.write(junk)
            self.assertEqual(self.bash(AERENDER), "allow", junk)
            self.assertEqual(self.run_gate("busy", None, self.session), "", junk)
            self.write("Write", {"file_path": "/s/n.md", "content": ELEVATE_NOTES})

    def test_junk_input_fails_open(self):
        for sub in ("prompt", "skill", "wrote", "gate", "nonsense"):
            self.assertEqual(self.run_gate(sub, raw="not json"), "")
            self.assertEqual(self.run_gate(sub, raw='["a list"]'), "")

    # --- compaction waits while notes are owed -----------------------------------------------
    @unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "bash or jq missing")
    def test_compaction_postponed_while_owed(self):
        cwd = os.path.join(self.d, "work")
        os.makedirs(cwd)
        tr = os.path.join(cwd, "t.jsonl")
        with open(tr, "w") as f:
            f.write(json.dumps({"message": {"usage": {"input_tokens": 1000, "cache_read_input_tokens": 0,
                                                      "cache_creation_input_tokens": 0}}}) + "\n")
        env = dict(self.env(), CLAUDE_CODE_AUTO_COMPACT_WINDOW="400000")
        payload = json.dumps({"trigger": "auto", "cwd": cwd, "session_id": self.session, "transcript_path": tr})
        guard = lambda: subprocess.run(["bash", GUARD], input=payload, capture_output=True, text=True,
                                       env=env, timeout=60).returncode
        self.assertEqual(guard(), 0)                           # nothing owed: compaction runs
        self.prompt("/elevate")
        self.assertEqual(guard(), 2)
        self.write("Write", {"file_path": "/s/n.md", "content": ELEVATE_NOTES})
        self.assertEqual(guard(), 0)

    # --- wiring ------------------------------------------------------------------------------
    def test_hooks_wired(self):
        with open(HOOKS) as f:
            h = json.load(f)["hooks"]
        cmds = {(ev, g.get("matcher", "")): [x["command"] for x in g["hooks"]] for ev in h for g in h[ev]}
        quoted = 'python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/review_gate.py" '
        self.assertIn(quoted + "prompt", cmds[("UserPromptSubmit", "")])
        self.assertIn(quoted + "skill", cmds[("PostToolUse", "Skill")])
        self.assertIn(quoted + "gate", cmds[("PreToolUse", "Bash")])
        wrote = [k for k in cmds if k[0] == "PostToolUse" and quoted + "wrote" in cmds[k]]
        self.assertEqual(len(wrote), 1)
        for tool in ("Write", "Edit", "MultiEdit", "NotebookEdit", "Bash"):
            self.assertIn(tool, wrote[0][1].split("|"))

    def test_note_lines_match_the_skills(self):
        # The lines the gate waits for are the ones the review skills tell Claude to write.
        plugins = os.path.join(ROOT, "..")
        el = os.path.join(plugins, "mastertools-c4d-redshift", "skills", "elevate", "SKILL.md")
        mc = os.path.join(plugins, "mastertools-motion-craft", "skills", "motion-critique", "SKILL.md")
        if not (os.path.isfile(el) and os.path.isfile(mc)):
            self.skipTest("review skills not beside this plugin")
        with open(el, encoding="utf-8") as f:
            el = f.read()
        with open(mc, encoding="utf-8") as f:
            mc = f.read()
        self.assertIn("\nRead: ", el)
        self.assertIn("\nCalibration: ", el)
        self.assertIn("Owed checks", mc)
        self.assertIn("\nRead in one line: ", mc)


if __name__ == "__main__":
    unittest.main()
