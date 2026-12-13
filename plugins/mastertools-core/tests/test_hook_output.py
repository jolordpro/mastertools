"""Every SessionStart command stays under Claude Code's 10,000-character hook output cap.

Over the cap a session gets only a file path and a 2,000-character preview, so the rules past
the preview never reach it. Each command in hooks/hooks.json runs here with a temp HOME and
CLAUDE_PLUGIN_ROOT set: with no profile, with profiles/EXAMPLE.md and with a large synthetic
profile. No network. Skips when sh is missing.
Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests
"""
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = 10000
HOOKS = os.path.join(ROOT, "hooks", "hooks.json")
RENDER = os.path.join(ROOT, "scripts", "render_rules.py")
EXAMPLE = os.path.join(ROOT, "..", "..", "profiles", "EXAMPLE.md")

spec = importlib.util.spec_from_file_location("rules_part", os.path.join(ROOT, "scripts", "rules_part.py"))
rules_part = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules_part)


def start_commands():
    with open(HOOKS) as f:
        d = json.load(f)
    return [h["command"] for g in d["hooks"]["SessionStart"] for h in g["hooks"]]


def allotted():
    """{rules file name: the part numbers hooks.json runs for it}"""
    out = {}
    for c in start_commands():
        m = re.search(r'render_rules\.py" "\$\{CLAUDE_PLUGIN_ROOT\}/rules/([^"]+)" --part (\d+)', c)
        if m:
            out.setdefault(m.group(1), []).append(int(m.group(2)))
    return out


def defaults_fields():
    names = []
    with open(os.path.join(ROOT, "rules", "DEFAULTS.md"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("## "):
                break
            m = re.match(r"^([A-Za-z_]+):", line)
            if m:
                names.append(m.group(1))
    return names


def large_profile():
    """Every default field and block filled, each block far longer than its default."""
    words = "Long profile text with plenty of words to stretch the render toward the cap. "
    lines = ["name: Alexandria Example-Longname", "pronouns: she/her/her", "review_gate: " + words * 2]
    lines += ["%s: %s" % (n, words * 3) for n in defaults_fields()]
    blocks = ("privacy", "ask_and_judge", "boards", "decide", "in_use", "open_and_flags", "local_tips", "other_threads")
    text = "\n".join(lines) + "\n\n"
    for b in blocks:
        text += "## Block: %s\n~~~\n%s\n~~~\n\n" % (b, "\n".join("- " + words * 3 for _ in range(4)))
    return text


@unittest.skipUnless(shutil.which("sh"), "sh missing")
class HookOutputCap(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="hook-cap-"))
        self.home = os.path.join(self.d, "home")
        os.makedirs(os.path.join(self.home, ".claude"))
        # The worst start: just compacted, inside an open sequence build, with a huge checkpoint.
        self.work = os.path.join(self.d, "work")
        os.makedirs(os.path.join(self.work, "buildplan"))
        with open(os.path.join(self.work, "buildplan", "BRIEF.md"), "w") as f:
            f.write("Sequence: Test build · status: building\n")
        lines = [f"- step {i}: " + "word " * 60 for i in range(400)] + ["- one long line " + "x" * 20000]
        with open(os.path.join(self.work, "PROGRESS.md"), "w") as f:
            f.write("# Progress\n\n## Now\nSequence: Test build\n" + "\n".join(lines) + "\n\n## Later\n- other\n")
        self.big = os.path.join(self.d, "big-profile.md")
        with open(self.big, "w", encoding="utf-8") as f:
            f.write(large_profile())

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def env(self, profile=None):
        e = {"PATH": os.environ.get("PATH", ""), "HOME": self.home, "CLAUDE_PLUGIN_ROOT": ROOT,
             "TMPDIR": self.d}
        if profile:
            e["CLAUDE_PLUGIN_OPTION_PROFILE"] = profile
        return e

    def profiles(self):
        out = [("no profile", None), ("large synthetic", self.big)]
        if os.path.isfile(EXAMPLE):
            out.append(("EXAMPLE.md", EXAMPLE))
        return out

    def test_every_start_command_under_cap(self):
        payload = json.dumps({"source": "compact", "cwd": self.work, "model": "claude-sonnet-x"})
        for label, profile in self.profiles():
            for c in start_commands():
                r = subprocess.run(["sh", "-c", c], input=payload.encode(), capture_output=True,
                                   env=self.env(profile), timeout=60)
                self.assertEqual(r.returncode, 0, (label, c, r.stderr))
                self.assertLess(len(r.stdout), CAP, f"{label}: {c} printed {len(r.stdout)} bytes")

    def test_part_commands_cover_the_count(self):
        slots = allotted()
        self.assertEqual(set(slots), {"ALWAYS-ON.md", "MODEL-ROUTING.md"})
        for label, profile in self.profiles():
            for name, nums in slots.items():
                self.assertEqual(sorted(nums), list(range(1, len(nums) + 1)), name)
                cmd = [sys.executable, "-I", RENDER, os.path.join(ROOT, "rules", name), "--count"]
                if profile:
                    cmd += ["--profile", profile]
                r = subprocess.run(cmd, capture_output=True, text=True, env=self.env(), timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertLessEqual(int(r.stdout), len(nums),
                                     f"{label}: {name} needs {r.stdout.strip()} parts, hooks.json runs {len(nums)}")

    def test_long_checkpoint_says_read_the_file(self):
        hook = os.path.join(ROOT, "hooks", "session-start.sh")
        run = lambda: subprocess.run(["sh", hook], input=json.dumps({"source": "compact", "cwd": self.work}),
                                     capture_output=True, text=True, env=self.env(), timeout=60).stdout
        if not shutil.which("jq"):
            self.skipTest("jq missing: the start hook prints nothing without it")
        out = run()  # the newest line is 20,000 characters: cut, never printed whole
        self.assertIn("Read the whole", out)
        self.assertIn("- one long line", out)
        self.assertLess(len(out), 5000)

    def test_parent_build_plus_compaction_in_subfolder(self):
        if not shutil.which("jq"):
            self.skipTest("jq missing")
        sub = os.path.join(self.work, "a much longer folder name " * 6, "another level of folders " * 4)
        os.makedirs(sub)
        with open(os.path.join(sub, "PROGRESS.md"), "w") as f:
            f.write("## Now\n" + "\n".join("- é😀 entry %d " % i + "ü" * 300 for i in range(60)) + "\n")
        with open(os.path.join(self.work, "buildplan", "GATE.md"), "w") as f:
            f.write("Gate B · status: open " + "g" * 5000 + "\n")
        with open(os.path.join(self.home, ".claude", "profile.md"), "w") as f:
            f.write("main_model: Opus for the whole thread " + "o" * 3000 + "\n")
        hook = os.path.join(ROOT, "hooks", "session-start.sh")
        r = subprocess.run(["sh", hook], input=json.dumps({"source": "compact", "cwd": sub, "model": "claude-sonnet-x"}).encode(),
                           capture_output=True, env=self.env(), timeout=60)
        self.assertEqual(r.returncode, 0)
        self.assertLess(len(r.stdout), CAP)  # bytes, never fewer than characters
        self.assertIn(b"Checkpoint from", r.stdout)

    def test_parts_rebuild_the_whole_file(self):
        for name in allotted():
            with open(os.path.join(ROOT, "rules", name), encoding="utf-8") as f:
                text = f.read()
            got = ""
            for i in range(1, len(rules_part.parts(text)) + 1):
                p = rules_part.render(text, i)
                if i > 1:
                    p = p.split("\n\n", 1)[1]  # drop the "(part N)" line
                got += p
            self.assertEqual(got, text, name)


if __name__ == "__main__":
    unittest.main()
