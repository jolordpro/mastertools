#!/usr/bin/env python3
"""Tests for the repo tools in tools/. Temp folders only, no network.

Run: python3 -I tests/test_tools.py
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")


def run(script, *args, cwd=None):
    p = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, script)] + list(args), cwd=cwd or ROOT,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(textwrap.dedent(text))


def make_plugin(base, name="mastertools-x"):
    pdir = os.path.join(base, "plugins", name)
    write(os.path.join(pdir, ".claude-plugin", "plugin.json"), json.dumps({"name": name}))
    return pdir


class TmpCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()


class LintSkillAdobe(TmpCase):
    def skill(self, header, folder="demo"):
        path = os.path.join(self.tmp, folder, "SKILL.md")
        write(path, "---\n" + header + "---\nBody.\n")
        return os.path.dirname(path)

    def test_clean_header_passes(self):
        code, out = run("lint_skill_adobe.py", self.skill("name: demo\ndescription: Checks demo files.\n"))
        self.assertEqual(code, 0, out)
        self.assertIn("PASS demo", out)

    def test_quoted_name_fails(self):
        code, out = run("lint_skill_adobe.py", self.skill('name: "demo"\ndescription: Checks demo files.\n'))
        self.assertEqual(code, 1, out)
        self.assertIn("name is quoted", out)

    def test_description_over_1024_fails(self):
        code, out = run("lint_skill_adobe.py", self.skill("name: demo\ndescription: " + "a" * 1025 + "\n"))
        self.assertEqual(code, 1, out)
        self.assertIn("1025 characters", out)

    def test_description_at_1024_passes(self):
        code, out = run("lint_skill_adobe.py", self.skill("name: demo\ndescription: " + "a" * 1024 + "\n"))
        self.assertEqual(code, 0, out)

    def test_colon_space_warns_and_strict_fails(self):
        d = self.skill("name: demo\ndescription: Checks demo files: all of them.\n")
        code, out = run("lint_skill_adobe.py", d)
        self.assertEqual(code, 0, out)
        self.assertIn("WARN demo", out)
        code, out = run("lint_skill_adobe.py", "--strict", d)
        self.assertEqual(code, 1, out)

    def test_strict_with_no_path_exits_2(self):
        code, out = run("lint_skill_adobe.py", "--strict")
        self.assertEqual(code, 2, out)


class CheckSkillRefs(TmpCase):
    def tree(self, cite):
        pdir = make_plugin(self.tmp)
        write(os.path.join(pdir, "skills", "real", "SKILL.md"), "---\nname: real\ndescription: x\n---\nSee %s.\n" % cite)

    def test_unresolved_ref_exits_1(self):
        self.tree("`mastertools-x:nope`")
        code, out = run("check_skill_refs.py", self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("mastertools-x:nope", out)

    def test_resolved_ref_exits_0(self):
        self.tree("`mastertools-x:real`")
        code, out = run("check_skill_refs.py", self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("0 unresolved", out)

    def test_short_plugin_name_is_reported(self):
        self.tree("`x:real`")
        code, out = run("check_skill_refs.py", self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("short plugin name", out)

    def test_root_without_plugins_exits_2(self):
        code, out = run("check_skill_refs.py", self.tmp)
        self.assertEqual(code, 2, out)
        self.assertIn("no plugins/ folder", out)
        self.assertNotIn("Traceback", out)

    def test_bare_run_checks_this_repo(self):
        code, out = run("check_skill_refs.py", cwd=self.tmp)
        self.assertIn("plugins,", out)
        self.assertNotIn("No such file", out)


class CheckCitedFiles(TmpCase):
    def skill(self, body):
        pdir = make_plugin(self.tmp)
        sdir = os.path.join(pdir, "skills", "s")
        write(os.path.join(sdir, "SKILL.md"), "---\nname: s\ndescription: x\n---\n" + body)
        return pdir, sdir

    def test_missing_reference_exits_1(self):
        self.skill("Read `references/missing.md` first.\n")
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("SKILL.md:5: missing references/missing.md", out)

    def test_existing_reference_exits_0(self):
        _, sdir = self.skill("Read [the guide](references/guide.md) and run `python3 scripts/x.py --in a`.\n")
        write(os.path.join(sdir, "references", "guide.md"), "Guide.\n")
        write(os.path.join(sdir, "scripts", "x.py"), "")
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 0, out)

    def test_plugin_root_variable_resolves(self):
        cite = "Run `python3 \"${CLAUDE_PLUGIN_ROOT}/skills/s/scripts/x.py\"`.\n"
        pdir, sdir = self.skill(cite)
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("missing ${CLAUDE_PLUGIN_ROOT}/skills/s/scripts/x.py", out)
        write(os.path.join(sdir, "scripts", "x.py"), "")
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 0, out)

    def test_reference_files_are_read_too(self):
        _, sdir = self.skill("Plain body.\n")
        write(os.path.join(sdir, "references", "a.md"), "See `scripts/gone.py`.\n")
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("references/a.md:1: missing scripts/gone.py", out)

    def test_urls_placeholders_globs_skipped(self):
        self.skill("`references/<topic>.md`, `scripts/*.py`, [x](https://example.com/references/a.md), `scripts/`\n")
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 0, out)

    def test_named_other_skill_resolves(self):
        pdir, _ = self.skill("Use `other`'s `references/moves.md`.\n")
        write(os.path.join(pdir, "skills", "other", "SKILL.md"), "---\nname: other\ndescription: x\n---\n")
        write(os.path.join(pdir, "skills", "other", "references", "moves.md"), "Moves.\n")
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 0, out)


    def test_root_without_skills_exits_2(self):
        code, out = run("check_cited_files.py", self.tmp)
        self.assertEqual(code, 2, out)
        self.assertIn("no SKILL.md found", out)


class RunTests(TmpCase):
    def add(self, rel, body):
        write(os.path.join(self.tmp, rel), body)

    def test_one_failing_file_exits_1(self):
        self.add("plugins/p/tests/test_ok.py", "import sys\nsys.exit(0)\n")
        self.add("plugins/p/tests/test_bad.py", "import sys\nprint('boom')\nsys.exit(1)\n")
        code, out = run("run_tests.py", "--root", self.tmp)
        self.assertEqual(code, 1, out)
        self.assertIn("PASS    plugins/p/tests/test_ok.py", out)
        self.assertIn("FAIL    plugins/p/tests/test_bad.py", out)
        self.assertIn("boom", out)

    def test_only_passing_file_exits_0(self):
        self.add("plugins/p/tests/test_ok.py", "import sys\nsys.exit(0)\n")
        code, out = run("run_tests.py", "--root", self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("1 passed, 0 failed", out)

    def test_filter_and_list(self):
        self.add("plugins/p/tests/test_ok.py", "")
        self.add("plugins/q/scripts/test_q.py", "")
        self.add("plugins/p/fixtures/test_fixture.py", "raise SystemExit(1)\n")
        self.add("plugins/p/knowledge/cards/test_card.py", "raise SystemExit(1)\n")
        self.add("tests/test_root.py", "")
        code, out = run("run_tests.py", "--root", self.tmp, "--list")
        self.assertEqual(code, 0, out)
        self.assertIn("plugins/q/scripts/test_q.py", out)
        self.assertIn("tests/test_root.py", out)
        self.assertNotIn("fixture", out)
        self.assertNotIn("test_card", out)
        code, out = run("run_tests.py", "--root", self.tmp, "--list", "plugins/q")
        self.assertIn("1 test file(s)", out)
        code, out = run("run_tests.py", "--root", self.tmp, "nothing-matches")
        self.assertEqual(code, 2, out)

    def test_skip_and_temp_home(self):
        self.add("plugins/p/tests/test_skip.py", "print('skipped: needs a tool that is not installed')\n")
        self.add("plugins/p/tests/test_home.py",
                 "import os, sys\nh = os.environ['HOME']\n"
                 "sys.exit(0 if os.path.isdir(h) and not os.listdir(h) and os.environ['CLAUDE_CONFIG_DIR'].startswith(h) else 1)\n")
        self.add("plugins/p/tests/test_numpy.py", "import numpy_missing_for_test\n")
        code, out = run("run_tests.py", "--root", self.tmp)
        self.assertIn("SKIP    plugins/p/tests/test_skip.py", out)
        self.assertIn("PASS    plugins/p/tests/test_home.py", out)
        self.assertIn("FAIL    plugins/p/tests/test_numpy.py", out)
        self.assertEqual(code, 1, out)

    def test_optional_module_skip_unless_strict(self):
        self.add("plugins/p/tests/test_np.py", "raise ModuleNotFoundError(\"No module named 'numpy'\")\n")
        # The runner reads the traceback text, so the message must match what Python prints.
        code, out = run("run_tests.py", "--root", self.tmp)
        self.assertIn("SKIP", out)
        self.assertEqual(code, 0, out)
        code, out = run("run_tests.py", "--root", self.tmp, "--strict-deps")
        self.assertEqual(code, 1, out)


    def test_self_skip_naming_module_fails_under_strict(self):
        self.add("plugins/p/tests/test_np2.py", "print('skipped: missing numpy')\n")
        code, out = run("run_tests.py", "--root", self.tmp)
        self.assertEqual(code, 0, out)
        self.assertIn("SKIP", out)
        code, out = run("run_tests.py", "--root", self.tmp, "--strict-deps")
        self.assertEqual(code, 1, out)
        self.assertIn("optional module missing under --strict-deps", out)

    def test_user_data_variables_are_scrubbed(self):
        self.add("plugins/p/tests/test_env.py",
                 "import os, sys\n"
                 "bad = [k for k in ('HANDOFF_DIR', 'CLAUDE_PLUGIN_OPTION_PROFILE', 'TIMECARD_LEDGER') if k in os.environ]\n"
                 "print(bad)\nsys.exit(1 if bad else 0)\n")
        env = dict(os.environ, HANDOFF_DIR=self.tmp, CLAUDE_PLUGIN_OPTION_PROFILE="x", TIMECARD_LEDGER="y")
        p = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "run_tests.py"), "--root", self.tmp],
                           env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        out = p.stdout.decode("utf-8", "replace")
        self.assertEqual(p.returncode, 0, out)
        self.assertIn("PASS    plugins/p/tests/test_env.py", out)


class RepoListsKnownTests(unittest.TestCase):
    def test_list_includes_plugin_tests(self):
        code, out = run("run_tests.py", "--list")
        self.assertEqual(code, 0, out)
        self.assertIn("plugins/mastertools-c4d-redshift/skills/cg-knowledge/scripts/test_cgk.py", out)
        self.assertIn("plugins/mastertools-frames/skills/composition/scripts/tests/test_metrics.py", out)
        self.assertIn("tests/test_tools.py", out)


if __name__ == "__main__":
    unittest.main()
