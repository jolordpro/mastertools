"""Tests for the adobe-uxp scripts: uxp_new.py (scaffold), uxp_check.py (static check), uxp_build.py (package).

Standard library only, no network, temp folders only, HOME pointed at a temp folder. uxp_build.py runs without
--install, so Adobe's installer is never called and no Adobe app is needed.
Run: python3 -I tests/test_uxp_scripts.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(PLUGIN, "skills", "adobe-uxp", "scripts")
NEW = os.path.join(SCRIPTS, "uxp_new.py")
CHECK = os.path.join(SCRIPTS, "uxp_check.py")
BUILD = os.path.join(SCRIPTS, "uxp_build.py")


class UxpScripts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="uxp-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.home)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.env["HOME"] = self.home

    def run_py(self, *args):
        return subprocess.run([sys.executable, "-I", *args], capture_output=True, text=True, timeout=120,
                              env=self.env, cwd=self.tmp)

    def scaffold(self, name="project", apps="PS,ID,PR", perm="fs"):
        project = os.path.join(self.tmp, name)
        r = self.run_py(NEW, project, "--name", "Probe Panel", "--id", "com.example.probe", "--apps", apps,
                        "--perm", perm)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return project

    def copy_project(self, project, name):
        dst = os.path.join(self.tmp, name)
        shutil.copytree(project, dst)
        return dst

    def config(self, project):
        with open(os.path.join(project, "uxp.config.json"), encoding="utf-8") as f:
            return json.load(f)

    def write_config(self, project, cfg):
        with open(os.path.join(project, "uxp.config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    # ---- uxp_new.py ------------------------------------------------------------------------------------
    def test_scaffold_writes_config_and_src(self):
        project = self.scaffold()
        cfg = self.config(project)
        self.assertEqual(cfg["id"], "com.example.probe")
        self.assertEqual(cfg["name"], "Probe Panel")
        self.assertEqual(cfg["version"], "1.0.0")
        self.assertEqual(cfg["apps"], ["PS", "ID", "PR"])
        self.assertEqual(cfg["permissions"], {"localFileSystem": "fullAccess"})
        src = os.path.join(project, "src")
        for f in ("index.html", "main.js", "panel.css", os.path.join("icons", "icon.png"),
                  os.path.join("icons", "icon@2x.png"), os.path.join("icons", "plugin@2x.png")):
            self.assertTrue(os.path.isfile(os.path.join(src, f)), f)
        for f in ("index.html", "main.js"):
            with open(os.path.join(src, f), encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("__NAME__", text, f)
            self.assertIn("Probe Panel", text, f)
        self.assertEqual(os.listdir(self.home), [], "the scaffold wrote into HOME")

    def test_scaffold_refuses_to_overwrite_and_bad_ids(self):
        project = self.scaffold()
        r = self.run_py(NEW, project, "--name", "X", "--id", "com.example.x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not overwriting", r.stderr)
        r = self.run_py(NEW, os.path.join(self.tmp, "other"), "--name", "X", "--id", "Not A Domain")
        self.assertNotEqual(r.returncode, 0)

    def test_scaffold_perm_code_sets_flag(self):
        cfg = self.config(self.scaffold(perm="fs,code"))
        self.assertIs(cfg["permissions"].get("allowCodeGenerationFromStrings"), True)

    # ---- uxp_check.py ----------------------------------------------------------------------------------
    def test_check_passes_fresh_scaffold(self):
        r = self.run_py(CHECK, self.scaffold())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("ERROR", r.stdout)
        self.assertIn("0 error(s)", r.stdout)

    def test_check_fails_bad_version(self):
        project = self.copy_project(self.scaffold(), "badversion")
        cfg = self.config(project)
        cfg["version"] = "1.0"
        self.write_config(project, cfg)
        r = self.run_py(CHECK, project)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"ERROR .*version '1\.0' must be x\.y\.z")

    def test_check_fails_bad_manifest_version_in_built_folder(self):
        folder = os.path.join(self.tmp, "manifest-only")
        os.makedirs(folder)
        manifest = {"manifestVersion": 5, "id": "com.example.probe.ps", "name": "Probe", "version": "1.0",
                    "main": "index.html", "host": {"app": "PS", "minVersion": "24.0.0"},
                    "entrypoints": [{"type": "panel", "id": "main"}], "requiredPermissions": {}}
        with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        r = self.run_py(CHECK, folder)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("must be x.y.z", r.stdout)

    def test_check_fails_code_generation_without_permission(self):
        project = self.copy_project(self.scaffold(), "noperm")
        with open(os.path.join(project, "src", "main.js"), "a", encoding="utf-8") as f:
            f.write("\nconst AsyncFunction = Object.getPrototypeOf(async function () {}).constructor;\n"
                    "const run = new AsyncFunction(\"require\", \"return 1\");\n")
        r = self.run_py(CHECK, project)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("allowCodeGenerationFromStrings isn't granted", r.stdout)
        # Granting the permission clears the error.
        cfg = self.config(project)
        cfg["permissions"]["allowCodeGenerationFromStrings"] = True
        self.write_config(project, cfg)
        r = self.run_py(CHECK, project)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_check_fails_empty_write(self):
        project = self.copy_project(self.scaffold(), "emptywrite")
        with open(os.path.join(project, "src", "main.js"), "a", encoding="utf-8") as f:
            f.write("\nasync function save(file) { await file.write(\"\"); }\n")
        r = self.run_py(CHECK, project)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("writeToFile: data cannot be null", r.stdout)

    # ---- uxp_build.py (never --install) ----------------------------------------------------------------
    def test_build_writes_one_ccx_per_app(self):
        project = self.scaffold()
        r = self.run_py(BUILD, project)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.config(project)["version"], "1.0.1", "the build must bump the patch version")
        dist = os.path.join(project, "dist")
        self.assertEqual(sorted(os.listdir(dist)),
                         ["Probe-Panel-ID.ccx", "Probe-Panel-PR.ccx", "Probe-Panel-PS.ccx"])
        hosts = {"PS": "PS", "ID": "ID", "PR": "premierepro"}
        for key, host in hosts.items():
            with zipfile.ZipFile(os.path.join(dist, "Probe-Panel-%s.ccx" % key)) as z:
                names = z.namelist()
                self.assertIn("manifest.json", names)
                self.assertIn("index.html", names)
                self.assertIn("config.js", names)
                m = json.loads(z.read("manifest.json"))
            self.assertEqual(m["manifestVersion"], 5)
            self.assertEqual(m["id"], "com.example.probe.%s" % key.lower())
            self.assertEqual(m["version"], "1.0.1")
            self.assertEqual(m["host"]["app"], host)
            self.assertEqual(m["requiredPermissions"], {"localFileSystem": "fullAccess"})
        self.assertEqual(os.listdir(self.home), [], "the build wrote into HOME")

    def test_built_package_passes_check(self):
        project = self.scaffold(apps="PS")
        self.assertEqual(self.run_py(BUILD, project, "--no-bump").returncode, 0)
        self.assertEqual(self.config(project)["version"], "1.0.0", "--no-bump must keep the version")
        out = os.path.join(self.tmp, "unzipped")
        with zipfile.ZipFile(os.path.join(project, "dist", "Probe-Panel-PS.ccx")) as z:
            z.extractall(out)
        r = self.run_py(CHECK, out)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_build_apps_flag_limits_packages(self):
        project = self.scaffold()
        r = self.run_py(BUILD, project, "--apps", "PS")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(os.listdir(os.path.join(project, "dist")), ["Probe-Panel-PS.ccx"])

    def test_build_refuses_bad_config_version(self):
        project = self.copy_project(self.scaffold(), "badbuild")
        cfg = self.config(project)
        cfg["version"] = "v1"
        self.write_config(project, cfg)
        r = self.run_py(BUILD, project)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("version must look like 1.2.3", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(project, "dist")))


if __name__ == "__main__":
    unittest.main()
