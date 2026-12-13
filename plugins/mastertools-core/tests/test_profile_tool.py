"""profile_tool.py: write, add, paste, on, path; and the house_rules slot in the always-on rules.

Every test runs the script as the setup skill does (python3 -I, a subprocess) inside a temp HOME,
so nothing reads or writes a real profile. No network.
Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests -p 'test_profile_tool.py'
"""
import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
TOOL = os.path.join(SCRIPTS, "profile_tool.py")
RENDER = os.path.join(SCRIPTS, "render_rules.py")
ALWAYS_ON = os.path.join(ROOT, "rules", "ALWAYS-ON.md")
ROUTING = os.path.join(ROOT, "rules", "MODEL-ROUTING.md")
EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(ROOT)), "profiles", "EXAMPLE.md")
sys.path.insert(0, SCRIPTS)
import profile_tool  # noqa: E402
import render_rules  # noqa: E402
import rules_part  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ("CLAUDE_CONFIG_DIR", "CLAUDE_PLUGIN_OPTION_PROFILE")}
        self.env["HOME"] = self.home
        self.profile = os.path.join(self.home, ".claude", "profile.md")

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, *args, env=None):
        return subprocess.run([sys.executable, "-I", TOOL, *args], capture_output=True, text=True,
                              env=env or self.env, timeout=30)

    def tool_in(self, *args):
        """Run profile_tool in this process with an explicit --profile: fast enough for bulk adds."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = profile_tool.main([args[0], "--profile", self.profile, *args[1:]])
        return code

    def read(self, path=None):
        with open(path or self.profile, encoding="utf-8") as f:
            return f.read()

    def render(self, template, part=None, profile=None):
        cmd = [sys.executable, "-I", RENDER, template, "--profile", profile or self.profile]
        if part:
            cmd += ["--part", str(part)]
        return subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=30)

    def write(self, strictness="full", *extra):
        return self.run_tool("write", "--name", "Sam", "--pronouns", "she", "--tech-level", "none",
                             "--banned-words", "synergy, paradigm", "--strictness", strictness, *extra)

    def full_render_len(self):
        """Characters the six start-hook commands print, rendered in process the way render_rules.main does."""
        df, db = render_rules.parse_profile(render_rules.DEFAULTS)
        pf, pb = render_rules.parse_profile(self.profile)
        v, blocks = render_rules.values({**df, **pf}, None), {**db, **pb}
        total = 0
        for t in (ALWAYS_ON, ROUTING):
            with open(t, encoding="utf-8") as f:
                out = render_rules.render(f.read(), v, blocks, sys.platform)
            total += sum(len(rules_part.render(out, n)) for n in (1, 2, 3))
        return total


class PathOrder(Base):
    def test_default_is_config_dir_profile(self):
        self.assertEqual(self.run_tool("path").stdout.strip(), self.profile)

    def test_config_dir_then_option_then_arg(self):
        env = dict(self.env, CLAUDE_CONFIG_DIR=os.path.join(self.home, "cfg"))
        self.assertEqual(self.run_tool("path", env=env).stdout.strip(),
                         os.path.join(self.home, "cfg", "profile.md"))
        env["CLAUDE_PLUGIN_OPTION_PROFILE"] = os.path.join(self.home, "opt.md")
        self.assertEqual(self.run_tool("path", env=env).stdout.strip(), os.path.join(self.home, "opt.md"))
        self.assertEqual(self.run_tool("path", "--profile", os.path.join(self.home, "arg.md"), env=env)
                         .stdout.strip(), os.path.join(self.home, "arg.md"))

    def test_empty_option_counts_as_unset(self):
        env = dict(self.env, CLAUDE_PLUGIN_OPTION_PROFILE="")
        self.assertEqual(self.run_tool("path", "--profile", "", env=env).stdout.strip(), self.profile)


class Write(Base):
    def test_write_then_render_shows_name_and_pronouns(self):
        r = self.write()
        self.assertEqual(r.returncode, 0, r.stderr)
        out = self.render(ALWAYS_ON, 1).stdout
        self.assertIn("Always-on rules for working with Sam", out)
        self.assertIn("Sam doesn't write code.", out)
        self.assertIn("synergy, paradigm", out)
        whole = "".join(self.render(ALWAYS_ON, p).stdout for p in (1, 2, 3))
        self.assertIn("protect her outcomes", whole)  # the form used before a noun
        self.assertNotIn("the user", out.split("\n")[0])

    def test_common_long_pronoun_forms_render_before_a_noun(self):
        for typed, poss in (("she/her/hers", "her"), ("they/them/theirs", "their"), ("he/him/his", "his")):
            if os.path.exists(self.profile):
                os.remove(self.profile)
            r = self.run_tool("write", "--name", "Sam", "--pronouns", typed)
            self.assertEqual(r.returncode, 0, r.stderr)
            whole = "".join(self.render(ALWAYS_ON, p).stdout for p in (1, 2, 3))
            self.assertIn(f"protect {poss} outcomes", whole, typed)
            self.assertNotRegex(whole, r"\b(hers|theirs) \w")

    def test_custom_three_forms_kept_as_typed(self):
        self.assertEqual(profile_tool.pronouns_value("xe/xem/xyr"), "xe/xem/xyr")

    def test_second_write_refused_then_force_keeps_backup(self):
        self.write()
        before = self.read()
        r = self.run_tool("write", "--name", "Alex")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.read(), before)
        self.assertFalse(os.path.exists(self.profile + ".bak"))
        r = self.run_tool("write", "--name", "Alex", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read(self.profile + ".bak"), before)
        self.assertIn("name: Alex", self.read())

    def test_force_keeps_house_rules(self):
        self.write()
        self.run_tool("add", "Use metric units.")
        self.run_tool("write", "--name", "Alex", "--force")
        self.assertIn("- Use metric units.", self.read())

    def test_force_keeps_other_fields_and_blocks(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            text = f.read()
        os.makedirs(os.path.dirname(self.profile), exist_ok=True)
        with open(self.profile, "w", encoding="utf-8") as f:
            f.write(text.replace("handover:", "review_gate: on\nhandover:"))
        r = self.run_tool("write", "--name", "Alex", "--strictness", "light", "--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        new = self.read()
        self.assertIn("name: Alex", new)
        self.assertNotIn("name: Sam", new)
        self.assertIn("review_gate: on", new)
        self.assertIn("handover: Hand over each finished file", new)
        self.assertIn("**Client work stays private.**", new)
        self.assertIn("- Use metric units in every measurement.", new)
        fields, blocks = render_rules.parse_profile(self.profile)
        self.assertEqual(blocks.get("boards"), "")  # light switches it off
        self.assertEqual(sum(1 for l in new.split("\n") if l.strip() == "## Block: privacy"), 1)

    def test_second_force_never_loses_first_backup(self):
        os.makedirs(os.path.dirname(self.profile), exist_ok=True)
        with open(self.profile, "w", encoding="utf-8") as f:
            f.write("name: Original\nbanned_words: synergy\n")
        self.assertEqual(self.run_tool("write", "--name", "B", "--force").returncode, 0)
        self.assertEqual(self.run_tool("write", "--name", "C", "--force").returncode, 0)
        folder = os.path.dirname(self.profile)
        copies = [n for n in os.listdir(folder) if n.startswith("profile.md.bak")]
        texts = [self.read(os.path.join(folder, n)) for n in copies]
        self.assertTrue(any("name: Original" in t for t in texts), copies)
        self.assertTrue(any("name: B" in t for t in texts), copies)
        # A third Replace with no change in between adds no extra copy.
        before = len(copies)
        self.assertEqual(self.run_tool("write", "--name", "C", "--force").returncode, 0)
        self.assertEqual(len([n for n in os.listdir(folder) if n.startswith("profile.md.bak")]), before + 1)

    def test_minimal_keeps_in_use_guards(self):
        self.write("minimal")
        whole = "".join(self.render(ALWAYS_ON, p).stdout for p in (1, 2, 3))
        for guard in ("Deletes go to a holding place first", "Restart, shut down or log out",
                      "Keep work out of temp folders"):
            self.assertIn(guard, whole)

    def test_empty_block_switches_default_off(self):
        self.write("full")
        self.assertIn("Boards travel light", self.render(ALWAYS_ON, 1).stdout)
        os.remove(self.profile)
        self.write("light")
        self.assertNotIn("Boards travel light", self.render(ALWAYS_ON, 1).stdout)
        whole = "".join(self.render(ALWAYS_ON, p).stdout for p in (1, 2, 3))
        self.assertIn("Private stays private", whole)  # privacy stays on

    def test_minimal_renders_fewer_chars_than_light_than_full(self):
        sizes = {}
        for s in ("full", "light", "minimal"):
            if os.path.exists(self.profile):
                os.remove(self.profile)
            self.assertEqual(self.write(s).returncode, 0)
            sizes[s] = self.full_render_len()
        self.assertLess(sizes["minimal"], sizes["light"])
        self.assertLess(sizes["light"], sizes["full"])

    def test_bad_pronouns_exit_2(self):
        self.assertEqual(self.run_tool("write", "--pronouns", "zz").returncode, 2)
        self.assertFalse(os.path.exists(self.profile))


class Add(Base):
    def test_same_text_twice_gives_one_bullet(self):
        self.write()
        self.assertEqual(self.run_tool("add", "Use metric units.").returncode, 0)
        r = self.run_tool("add", "use metric units")
        self.assertEqual(r.returncode, 1)
        text = self.read()
        self.assertEqual(len(re.findall(r"(?im)^- use metric units", text)), 1)
        self.assertIn("## House rules", text)

    def test_add_without_profile_creates_one_and_renders(self):
        self.assertEqual(self.run_tool("add", "Reply in British English.").returncode, 0)
        out = self.render(ALWAYS_ON, 2).stdout + self.render(ALWAYS_ON, 1).stdout
        self.assertIn("## House rules", out)
        self.assertIn("- Reply in British English.", out)

    def test_cap_refuses_and_says_so(self):
        self.write()
        long_rule = "x" * 700
        self.assertEqual(self.run_tool("add", long_rule + "a").returncode, 0)
        self.assertEqual(self.run_tool("add", long_rule + "b").returncode, 0)
        r = self.run_tool("add", long_rule + "c")
        self.assertEqual(r.returncode, 1)
        self.assertIn("1500", r.stderr)
        self.assertNotIn(long_rule + "c", self.read())

    def test_stdin_text_kept_word_for_word(self):
        self.write()
        for text in ("Prices in $USD and `code` with \"quotes\"", "-v"):
            r = subprocess.run([sys.executable, "-I", TOOL, "add", "--", "-"], input=text + "\n",
                               capture_output=True, text=True, env=self.env, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"- {text}\n", self.read())

    def test_add_through_symlink_keeps_the_link(self):
        target = os.path.join(self.home, "sync", "profile.md")
        os.makedirs(os.path.dirname(target))
        os.makedirs(os.path.dirname(self.profile))
        with open(target, "w", encoding="utf-8") as f:
            f.write("name: Sam\n")
        os.symlink(target, self.profile)
        self.assertEqual(self.run_tool("add", "Use metric units.").returncode, 0)
        self.assertTrue(os.path.islink(self.profile))
        self.assertIn("- Use metric units.", self.read(target))

    def test_token_braces_neutralised(self):
        self.run_tool("add", "Say {{name}} twice")
        self.assertNotIn("{{", self.read())


class HouseRulesSlot(Base):
    def test_full_block_keeps_every_part_under_cap_and_three_parts(self):
        self.write()
        for i in range(30):
            self.tool_in("add", f"House rule number {i:02d}: keep every reply short and to the point.")
        body = self.read().split("## House rules", 1)[1]
        self.assertGreater(len(body), 1300)  # near the 1,500 cap
        count = subprocess.run([sys.executable, "-I", RENDER, ALWAYS_ON, "--count", "--profile", self.profile],
                               capture_output=True, text=True, env=self.env).stdout.strip()
        self.assertLessEqual(int(count), 3)
        for p in (1, 2, 3):
            r = self.render(ALWAYS_ON, p)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertLess(len(r.stdout), 9900)

    def test_no_profile_drops_slot(self):
        out = "".join(self.render(ALWAYS_ON, p).stdout for p in (1, 2, 3))
        self.assertNotIn("house_rules", out)
        self.assertNotIn("House rules", out)


class Paste(Base):
    def test_paste_short_with_banned_words(self):
        self.write()
        for i in range(40):
            self.tool_in("add", f"Rule {i:02d}: prefer plain words over jargon in every summary.")
        r = self.run_tool("paste")
        self.assertEqual(r.returncode, 0)
        out = r.stdout.rstrip("\n")
        self.assertLessEqual(len(out), 1500)
        self.assertIn("synergy, paradigm", out)
        self.assertIn("Sam (she/her/her)", out)
        self.assertIn("House rules:", out)

    def test_paste_without_profile(self):
        r = self.run_tool("paste")
        self.assertEqual(r.returncode, 0)
        self.assertLessEqual(len(r.stdout.rstrip("\n")), 1500)
        self.assertNotIn("Working with", r.stdout)


class On(Base):
    def test_on_lists_blocks_and_part_sizes(self):
        self.write("light")
        out = self.run_tool("on").stdout
        self.assertIn("Default blocks off: ", out)
        self.assertRegex(out, r"Default blocks off: .*boards")
        self.assertRegex(out, r"ALWAYS-ON\.md: \d parts, part 1 [\d,]+ chars")
        self.assertIn("name=Sam", out)


class Clean(unittest.TestCase):
    def test_no_home_paths_in_script(self):
        with open(TOOL, encoding="utf-8") as f:
            text = f.read()
        self.assertIsNone(re.search(r"/(Users|home)/[A-Za-z]", text))


if __name__ == "__main__":
    unittest.main()
