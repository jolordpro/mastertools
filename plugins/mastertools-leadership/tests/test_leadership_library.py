"""leadership-coach library.py: finding the library, saving its location, checking section pointers.

Most tests run on a small fake library in a temp folder. The rest use the copy bundled with this
plugin (library/) and the five bundled skills. Nothing reads or writes the real home folder: the
saved-location file is pointed at a temp folder, and command-line runs get a temp HOME.
Standard library only, no network. Run: python3 -I plugins/mastertools-leadership/tests/test_leadership_library.py
"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = pathlib.Path(__file__).resolve().parents[1]
SKILLS = PLUGIN / "skills"
LIBRARY = PLUGIN / "library"
SCRIPT = SKILLS / "leadership-coach" / "scripts" / "library.py"
LEADERSHIP = ("leadership-coach", "cascade-diagnostic", "containment-decision",
              "capacity-audit", "judgment-drift-check")

# -I leaves the script's own folder off sys.path, so add it before importing.
sys.dont_write_bytecode = True  # leave no __pycache__ inside the plugin
if str(SCRIPT.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPT.parent))
import library  # noqa: E402

PAGE = "Core_Canonical_Super_Pages/Toy_Page.md"
# Home-folder prefixes on macOS and Linux, built from parts so this file never holds one itself.
MACHINE_PATHS = tuple("/" + d + "/" for d in ("Users", "home"))


def fake_library(root):
    root = pathlib.Path(root)
    (root / "Core_Canonical_Super_Pages").mkdir(parents=True)
    (root / "CLAUDE.md").write_text("# rules\n", encoding="utf-8")
    (root / "00_START_HERE.md").write_text("# Start\n## 6. Person vs System\n## 7. Escalation\n",
                                           encoding="utf-8")
    (root / "04_Retrieval.md").write_text("## 8. Sets\nPath K: stay brief.\n", encoding="utf-8")
    (root / PAGE).write_text("# Toy\n## 2. Frame\n### 2.1 One\n### 2.2 Two\n## 4. Questions\n",
                             encoding="utf-8")
    (root / "MANIFEST.json").write_text(json.dumps(
        {"package_version": "1.0", "core_super_pages": [{"file": PAGE, "id": "TOY-001"}]}),
        encoding="utf-8")
    return root


def skill(folder, body):
    d = pathlib.Path(folder) / "toy-skill"
    d.mkdir(parents=True, exist_ok=True)
    text = ("---\nname: toy\n---\n```\n<REPO> = the folder\n"
            f"PAGE = <REPO>/{PAGE}\n```\n\n{body}\n")
    (d / "SKILL.md").write_text(text, encoding="utf-8")
    return d / "SKILL.md"


def quiet(fn, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        res = fn(*a)
    return res, buf.getvalue()


def clean_env(home):
    """A minimal environment for a command-line run: temp HOME, no library override."""
    return {"PATH": os.environ.get("PATH", ""), "HOME": str(home)}


class Isolated(unittest.TestCase):
    """Points the saved-location file at a temp folder and clears the env override."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="lib-test-"))
        self.saved = (library.CONFIG, library.BUNDLED, os.environ.get("LEADERSHIP_LIBRARY_DIR"))
        library.CONFIG = self.tmp / "config" / "dir"
        os.environ.pop("LEADERSHIP_LIBRARY_DIR", None)

    def tearDown(self):
        library.CONFIG, library.BUNDLED = self.saved[0], self.saved[1]
        if self.saved[2] is None:
            os.environ.pop("LEADERSHIP_LIBRARY_DIR", None)
        else:
            os.environ["LEADERSHIP_LIBRARY_DIR"] = self.saved[2]
        shutil.rmtree(self.tmp)


class Locate(Isolated):
    def setUp(self):
        super().setUp()
        self.lib = fake_library(self.tmp / "lib")

    def test_nothing_set_uses_the_bundled_copy(self):
        root, why = library.locate()
        self.assertEqual(root, LIBRARY)
        self.assertIn("bundled", why)

    def test_no_bundled_copy_and_nothing_set_is_not_reachable(self):
        library.BUNDLED = self.tmp / "no-library-here"
        root, why = library.locate()
        self.assertIsNone(root)
        self.assertIn("not set", why)
        self.assertEqual(quiet(library.cmd_where)[0], library.NOT_REACHABLE)

    def test_env_finds_library(self):
        os.environ["LEADERSHIP_LIBRARY_DIR"] = str(self.lib)
        self.assertEqual(library.locate()[0], self.lib)

    def test_env_pointing_at_a_broken_copy_is_not_reachable(self):
        (self.lib / PAGE).unlink()
        os.environ["LEADERSHIP_LIBRARY_DIR"] = str(self.lib)
        root, why = library.locate()
        self.assertIsNone(root)
        self.assertIn("Toy_Page.md", why)

    def test_set_refuses_a_folder_that_is_not_the_library(self):
        not_lib = self.tmp / "just-a-folder"
        not_lib.mkdir()
        (not_lib / "notes.md").write_text("# notes\n", encoding="utf-8")
        code, out = quiet(library.cmd_set, str(not_lib))
        self.assertEqual(code, 1)
        self.assertIn("Nothing saved", out)
        self.assertFalse(library.CONFIG.exists())

    def test_set_saves_a_real_library(self):
        self.assertEqual(quiet(library.cmd_set, str(self.lib))[0], 0)
        self.assertEqual(library.CONFIG.read_text(encoding="utf-8").strip(), str(self.lib.resolve()))
        self.assertEqual(library.locate()[0], self.lib.resolve())


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="lib-home-"))

    def tearDown(self):
        shutil.rmtree(self.home)

    def run_script(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], env=clean_env(self.home),
                              capture_output=True, text=True, timeout=60)

    def test_where_with_a_fresh_home_uses_the_bundled_copy(self):
        r = self.run_script("where")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(pathlib.Path(r.stdout.splitlines()[0]).resolve(), LIBRARY.resolve())
        self.assertIn("bundled", r.stdout)
        self.assertEqual(list(self.home.iterdir()), [], "where must not write to HOME")

    def test_set_refuses_a_folder_that_is_not_the_library(self):
        r = self.run_script("set", str(self.home))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertFalse((self.home / ".config").exists())

    def test_check_passes_on_the_bundled_skills(self):
        r = self.run_script("check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"\d+ pointers checked, 0 broken")


class Pointers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lib-test-")
        self.pages = library.Pages(fake_library(os.path.join(self.tmp, "lib")))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def errors(self, body):
        return library.check_skill(skill(self.tmp, body), self.pages)[0]

    def test_good_pointers_pass(self):
        body = ("Use §2.1 and §2.2, then §4 of `PAGE`.\n\n"
                "Escalate per `00_START_HERE.md` §7.\n\n"
                "Each Super Page's §4 holds questions.\n\n"
                "TOY-001 §2.2 again. `04_Retrieval.md` (§ Path K) stays brief.")
        self.assertEqual(self.errors(body), [])

    def test_missing_heading_fails(self):
        self.assertEqual(len(self.errors("See §2.9 of `PAGE`.")), 1)

    def test_pointer_binds_to_the_page_named_before_it(self):
        # §7 exists in 00_START_HERE but not in the default page: the paragraph decides.
        self.assertEqual(self.errors("`00_START_HERE.md` §7."), [])
        self.assertEqual(len(self.errors("See §7.")), 1)

    def test_missing_passage_fails(self):
        self.assertEqual(len(self.errors("`04_Retrieval.md` (§ Path Q).")), 1)


class BundledSkills(Isolated):
    def test_every_pointer_lands(self):
        code, out = quiet(library.cmd_check, str(SKILLS))
        self.assertEqual(code, 0, out)

    def test_a_renamed_pointer_in_a_copy_fails_check(self):
        copy = self.tmp / "skills"
        for name in LEADERSHIP:
            shutil.copytree(SKILLS / name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
        target = copy / "leadership-coach" / "SKILL.md"
        text = target.read_text(encoding="utf-8")
        self.assertIn("§6", text)
        target.write_text(text.replace("§6", "§96", 1), encoding="utf-8")
        code, out = quiet(library.cmd_check, str(copy))
        self.assertEqual(code, 1, out)
        self.assertIn("§96", out)


class NoMachinePaths(unittest.TestCase):
    def test_no_skill_keeps_a_machine_path(self):
        for name in LEADERSHIP:
            text = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
            for prefix in MACHINE_PATHS:
                self.assertNotIn(prefix, text, name)
            self.assertIn("library.py", text, name)

    def test_no_library_file_keeps_a_machine_path(self):
        files = [p for p in LIBRARY.rglob("*") if p.is_file()]
        self.assertGreater(len(files), 0)
        for p in files:
            text = p.read_text(encoding="utf-8")
            for prefix in MACHINE_PATHS:
                self.assertNotIn(prefix, text, p.name)


if __name__ == "__main__":
    unittest.main()
