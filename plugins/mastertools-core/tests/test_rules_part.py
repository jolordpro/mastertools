"""rules_part.py cuts a rules file at its "## " headings into parts under LIMIT characters.

Run: python3 -I -m unittest discover -s plugins/mastertools-core/tests
"""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "rules_part.py")

spec = importlib.util.spec_from_file_location("rules_part", SCRIPT)
rules_part = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules_part)


def doc(sections, size):
    return "# Rules\n\nintro\n" + "".join("## S%d\n%s\n" % (i, "y" * size) for i in range(sections))


class RulesPart(unittest.TestCase):
    def test_parts_cut_at_headings_under_limit(self):
        text = doc(6, rules_part.LIMIT // 3)
        ps = rules_part.parts(text)
        self.assertGreater(len(ps), 1)
        self.assertEqual("".join(ps), text)  # nothing lost, nothing added
        for i, p in enumerate(ps):
            self.assertLessEqual(len(p), rules_part.LIMIT)
            if i:
                self.assertTrue(p.startswith("## "), "a part starts at a heading")

    def test_small_file_is_one_part(self):
        self.assertEqual(rules_part.parts(doc(2, 100)), [doc(2, 100)])

    def test_later_parts_carry_the_title(self):
        text = doc(6, rules_part.LIMIT // 3)
        self.assertTrue(rules_part.render(text, 2).startswith("# Rules (part 2)\n\n## "))
        self.assertEqual(rules_part.render(text, 1), rules_part.parts(text)[0])

    def test_part_past_the_count_prints_nothing(self):
        text = doc(6, rules_part.LIMIT // 3)
        n = len(rules_part.parts(text))
        self.assertEqual(rules_part.render(text, n + 1), "")
        self.assertEqual(rules_part.render(text, 0), "")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        f = os.path.join(d, "r.md")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(text)
        run = lambda *a: subprocess.run([sys.executable, "-I", SCRIPT, f, *a], capture_output=True, text=True, timeout=30)
        self.assertEqual(run("--count").stdout.strip(), str(n))
        r = run(str(n + 1))
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertTrue(run("2").stdout.startswith("# Rules (part 2)"))

    def test_missing_file_prints_nothing(self):
        r = subprocess.run([sys.executable, "-I", SCRIPT, "/nonexistent/rules.md", "1"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
