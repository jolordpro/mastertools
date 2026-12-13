"""render_rules.py fills a rules template from a profile for the start hook.

Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests
No network; every profile and template is written to a temp folder.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "render_rules.py")


class RenderRules(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="render-rules-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def run_render(self, template, profile=None, *extra):
        t = self.write("template.md", template)
        cmd = [sys.executable, "-I", SCRIPT, t, *extra]
        if profile is not None:
            cmd += ["--profile", self.write("profile.md", profile)]
        env = {"PATH": os.environ.get("PATH", ""), "HOME": self.d}
        return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=30)

    def out(self, template, profile=None, *extra):
        r = self.run_render(template, profile, *extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_field_fill(self):
        self.assertEqual(self.out("Hello {{name}}, see {{handover_x}}.\n", "name: Sam\nhandover_x: the files\n"),
                         "Hello Sam, see the files.\n")

    def test_no_profile_is_the_user(self):
        self.assertEqual(self.out("Ask {{name}} first; {{name's}} call.\n"), "Ask the user first; the user's call.\n")

    def test_capitalised_at_sentence_start(self):
        self.assertEqual(self.out("{{name}} decides. {{he}} picks.\n", "name: sam\npronouns: he/him/his\n"),
                         "Sam decides. He picks.\n")

    def test_pronouns(self):
        t = "{{name}} says {{he}} wants {{his}} file; tell {{him}}.\n"
        self.assertEqual(self.out(t, "name: Sam\npronouns: he/him/his\n"), "Sam says he wants his file; tell him.\n")
        self.assertEqual(self.out(t, "name: Sam\npronouns: she/her\n"), "Sam says she wants her file; tell her.\n")
        self.assertEqual(self.out(t, "name: Sam\npronouns: they/them/their\n"),
                         "Sam says they wants their file; tell them.\n")
        self.assertEqual(self.out(t, "name: Sam\npronouns: they/xem/xyr\n"), "Sam says they wants xyr file; tell xem.\n")

    def test_verb_agreement(self):
        t = "{{he}} {{s:sees|see}} it.\n"
        self.assertEqual(self.out(t, "pronouns: she/her/her\n"), "She sees it.\n")
        self.assertEqual(self.out(t, "pronouns: they/them/their\n"), "They see it.\n")
        self.assertEqual(self.out(t), "They see it.\n")

    def test_plus_forms(self):
        t = "A{{+extra}}.\n{{extra+}}B\n"
        self.assertEqual(self.out(t, "extra: x\n"), "A x.\nX B\n")  # capitalised at the start of a line
        self.assertEqual(self.out(t, "name: Sam\n"), "A.\nB\n")

    def test_empty_field_drops_its_line(self):
        self.assertEqual(self.out("keep\n- {{missing_field}} here\nkeep too\n"), "keep\nkeep too\n")
        self.assertEqual(self.out("keep\n- {{empty}} here\n", "empty:\n"), "keep\n")

    def test_switch_field_off_words_render_empty(self):
        t = "steps are lost.{{+review_gate}}\n"
        for word in ("off", "no", "False", "none", "0"):
            self.assertEqual(self.out(t, "review_gate: " + word + "\n"), "steps are lost.\n", word)
        self.assertEqual(self.out(t, "review_gate: renders wait.\n"), "steps are lost. renders wait.\n")
        self.assertEqual(self.out("other: {{x}}\n", "x: off\n"), "other: off\n")  # only switch fields

    def test_shipped_routing_line_with_gate_off(self):
        with open(os.path.join(ROOT, "rules", "MODEL-ROUTING.md"), encoding="utf-8") as f:
            text = f.read()
        out = self.out(text, "review_gate: off\n")
        line = [l for l in out.splitlines() if "Skill steps survive compaction" in l][0]
        self.assertTrue(line.endswith("steps left out of it are lost."), line)

    def test_block_default_and_override(self):
        t = "top\n{{block:privacy}}\nend\n"
        default = self.out(t)
        self.assertIn("Private data", default)  # the default block from DEFAULTS.md
        custom = self.out(t, "name: Sam\n\n## Block: privacy\n~~~\n- mine, {{name}}\n~~~\n")
        self.assertIn("- mine, Sam", custom)
        self.assertNotIn("Private data", custom)

    def test_empty_profile_block_switches_default_off(self):
        out = self.out("top\n{{block:privacy}}\nend\n", "name: Sam\n\n## Block: privacy\n~~~\n~~~\n")
        self.assertEqual(out, "top\nend\n")

    def test_mac_section(self):
        t = "a\n{{#mac}}\nmac only\n{{/mac}}\nb\n"
        self.assertEqual(self.out(t, None, "--platform", "darwin"), "a\nmac only\nb\n")
        self.assertEqual(self.out(t, None, "--platform", "linux"), "a\nb\n")

    def test_count_and_part(self):
        big = "# Title\n\n" + "".join("## S%d\n%s\n" % (i, "w " * 2500) for i in range(4))
        n = int(self.out(big, None, "--count").strip())
        self.assertGreater(n, 1)
        p2 = self.out(big, None, "--part", "2")
        self.assertTrue(p2.startswith("# Title (part 2)\n"))
        self.assertEqual(self.out(big, None, "--part", str(n + 1)), "")

    def test_over_max_chars_exits_1(self):
        r = self.run_render("x" * 500 + "\n", None, "--max-chars", "100")
        self.assertEqual(r.returncode, 1)
        self.assertIn("over 100", r.stderr)
        self.assertEqual(self.run_render("short\n", None, "--max-chars", "100").returncode, 0)

    def test_shipped_rules_render_under_cap(self):
        for name in ("ALWAYS-ON.md", "MODEL-ROUTING.md"):
            for profile in (None, os.path.join(ROOT, "..", "..", "profiles", "EXAMPLE.md")):
                if profile and not os.path.isfile(profile):
                    continue
                with open(os.path.join(ROOT, "rules", name), encoding="utf-8") as f:
                    text = f.read()
                for part in (1, 2, 3):
                    cmd = [sys.executable, "-I", SCRIPT, os.path.join(ROOT, "rules", name), "--part", str(part)]
                    if profile:
                        cmd += ["--profile", profile]
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                                       env={"PATH": os.environ.get("PATH", ""), "HOME": self.d})
                    self.assertEqual(r.returncode, 0, (name, part, r.stderr))
                    self.assertLess(len(r.stdout), 9900, (name, part))
                self.assertTrue(text)


if __name__ == "__main__":
    unittest.main()
