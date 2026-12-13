"""teardown skill: the pure-Python parts run without Cinema 4D.

td_core.py holds the maths (sections, energy, angles, solo sums, F32 files). These tests feed it known
inputs and known misses, so a silent pass can't hide a broken checker.
Run from the repo root: python3 -I -m unittest discover -s plugins/mastertools-c4d-redshift/tests -p 'test_teardown.py'
Never imports the real c4d module: the c4dpy scripts run against tests/fixtures/teardown_stub/c4d.py.
No network; HOME points at a temp folder for the whole run.
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "teardown", "scripts")
sys.path.insert(0, SCRIPTS)
import td_core  # noqa: E402

_HOME = None
_OLD_HOME = None


def setUpModule():
    global _HOME, _OLD_HOME
    _OLD_HOME = os.environ.get("HOME")
    _HOME = tempfile.TemporaryDirectory()
    os.environ["HOME"] = _HOME.name


def tearDownModule():
    if _OLD_HOME is None:
        os.environ.pop("HOME", None)
    else:
        os.environ["HOME"] = _OLD_HOME
    _HOME.cleanup()


def write_f32(path, w, h, values):
    with open(path, "wb") as fh:
        fh.write(("F32 %d %d\n" % (w, h)).encode())
        fh.write(struct.pack("<%df" % len(values), *values))


class Names(unittest.TestCase):
    def test_wrong_name_suggests_the_right_one(self):
        msg = td_core.not_found_message("Hero", "LOGO-Badg", ["LOGO-Badge", "Camera", "Floor"])
        self.assertIn("LOGO-Badge", msg)
        self.assertNotIn("Floor", msg)

    def test_no_close_name(self):
        self.assertNotIn("Closest", td_core.not_found_message("Hero", "zzzz", ["Camera"]))


class Geometry(unittest.TestCase):
    def test_densify_catches_a_flat_face(self):
        # one big square face spanning the cut: corners alone miss y=0, edge samples catch it (trap 1)
        sq = [(-10, -10, 0), (10, -10, 0), (10, 10, 0), (-10, 10, 0)]
        self.assertEqual(td_core.section(sq, "y", 0.0), [])
        self.assertTrue(td_core.section(td_core.densify(sq, 1.5), "y", 0.0))

    def test_section_front_and_back(self):
        pts = [(0.5, 0.0, -3.0), (0.5, 0.0, 2.0), (5.0, 0.0, -1.0)]
        rows = td_core.section(pts, "y", 0.0)
        self.assertEqual(rows[0], [0.0, -3.0, 2.0])
        self.assertEqual(rows[1], [4.0, -1.0, -1.0])

    def test_parse_cuts(self):
        cuts = td_core.parse_cuts("y=23, x=-10")
        self.assertEqual([(c[1], c[2]) for c in cuts], [("y", 23.0), ("x", -10.0)])
        with self.assertRaises(ValueError):
            td_core.parse_cuts("z=4")

    def test_auto_cuts_inside_box(self):
        cuts = td_core.auto_cuts(((-100, -50, -5), (100, 150, 5)))
        self.assertEqual(len(cuts), 3)
        self.assertEqual(cuts[0][2], 50.0)
        self.assertEqual(cuts[2][2], 0.0)

    def test_base_face_ignores_bevel_tip(self):
        pts = [(0, 0, -5.5)] * 3 + [(0, 0, -5.0)] * 50 + [(0, 0, 4.0)] * 40
        self.assertAlmostEqual(td_core.base_face(pts), -5.0)

    def test_ranges_tallest_deepest(self):
        sections = {"cut": {"body": [[0, -5.0, 4.0]], "cap": [[0, -6.0, -5.0]]}}
        r = td_core.section_ranges(sections, face=-5.0)
        self.assertEqual(r["cap"]["height_top"], 1.0)
        self.assertEqual(td_core.tallest_and_deepest(r), ("cap", "body"))


class Lights(unittest.TestCase):
    def test_hfov(self):
        self.assertAlmostEqual(td_core.hfov_deg(36, 36), 53.1301, places=3)
        self.assertAlmostEqual(td_core.hfov_deg(18), 90.0, places=3)

    def test_energy(self):
        self.assertAlmostEqual(td_core.energy(0.39, 2), 1.56)
        self.assertAlmostEqual(td_core.energy(1.0, 0), 1.0)

    def test_angles(self):
        az, el, d = td_core.light_angles((0, 0, -100), (0, 0, 0))
        self.assertEqual((az, el, d), (0.0, 0.0, 100.0))
        az, el, _ = td_core.light_angles((100, 100, 0), (0, 0, 0))
        self.assertEqual(az, 90.0)
        self.assertEqual(el, 45.0)


class Camera(unittest.TestCase):
    def test_screen_width_fills_frame(self):
        hfov = 90.0
        self.assertAlmostEqual(td_core.screen_width(200, 100, hfov), 1.0, places=3)

    def test_face_angle_and_most_square(self):
        self.assertEqual(td_core.face_angle((0, 0, -1), (0, 0, -5)), 0.0)
        self.assertEqual(td_core.face_angle((0, 0, -1), (1, 0, 0)), 90.0)
        rows = [{"f": 0, "face_angle_deg": 30}, {"f": 1, "face_angle_deg": 2}, {"f": 2, "face_angle_deg": 2}]
        self.assertEqual(td_core.most_square(rows), 1)


class SoloSum(unittest.TestCase):
    def setUp(self):
        self.a = [0.2, 0.4, 0.0, 0.1] * 25
        self.b = [0.1, 0.0, 0.3, 0.1] * 25
        self.none = [0.05] * 100                     # an emissive patch in every frame (trap 8)
        self.full = [x + y + n for x, y, n in zip(self.a, self.b, self.none)]
        self.sa = [x + n for x, n in zip(self.a, self.none)]
        self.sb = [x + n for x, n in zip(self.b, self.none)]

    def test_known_match_passes(self):
        r = td_core.solo_sum_check([self.sa, self.sb], self.none, self.full)
        self.assertTrue(r["pass"], r)
        self.assertLess(r["rel_mean_err"], 1e-6)

    def test_forgetting_the_dark_frame_fails(self):
        r = td_core.solo_sum_check([self.sa, self.sb], None, self.full)
        self.assertFalse(r["pass"], r)

    def test_missing_light_fails(self):
        r = td_core.solo_sum_check([self.sa], self.none, self.full)
        self.assertFalse(r["pass"], r)

    def test_size_mismatch_raises(self):
        with self.assertRaises(ValueError):
            td_core.solo_sum_check([self.sa[:10]], None, self.full)

    def test_default_lit_none_frame_gets_a_note(self):
        # trap 20: a none frame lit by a default light is brighter than the solos
        lit_none = [0.4] * 100
        r = td_core.solo_sum_check([self.sa, self.sb], lit_none, self.full)
        self.assertFalse(r["pass"], r)
        self.assertIn("trap 20", r.get("note", ""))

    def test_honest_none_frame_has_no_note(self):
        r = td_core.solo_sum_check([self.sa, self.sb], self.none, self.full)
        self.assertNotIn("note", r)


class F32Files(unittest.TestCase):
    def test_round_trip_and_bad_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.f32")
            write_f32(p, 2, 1, [0.0, 0.5, 1.0, 2.0, 3.0, 4.0])
            w, h, v = td_core.read_f32(p)
            self.assertEqual((w, h), (2, 1))
            self.assertAlmostEqual(v[1], 0.5)
            bad = os.path.join(d, "bad.f32")
            with open(bad, "wb") as fh:
                fh.write(b"PNG 2 1\n")
            with self.assertRaises(ValueError):
                td_core.read_f32(bad)



STUB = os.path.join(ROOT, "tests", "fixtures", "teardown_stub")


def run_stub(script, **env):
    """Run a c4dpy script against the fake c4d module. Returns (exit code, output)."""
    e = {k: v for k, v in os.environ.items()
         if not k.startswith(("SCENE", "HERO", "PARTS", "CUTS", "FRAME", "OUT", "MODE", "PYTHON"))}
    e.update({"PYTHONPATH": STUB, "OUT": os.path.join(os.environ["HOME"], "out")})
    e.update(env)
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)], capture_output=True, text=True, env=e, timeout=60)
    return r.returncode, r.stdout + r.stderr


class ArgumentsWithoutC4D(unittest.TestCase):
    """The c4dpy scripts stop cleanly, with a named code, before doing any work (no C4D, no GPU)."""

    def setUp(self):
        self.scene = os.path.join(STUB, "c4d.py")          # any existing file stands in for the .c4d

    def test_wrong_hero_exits_3_with_closest_name(self):
        for script in ("teardown_readout.py", "closeup.py", "light_solo.py"):
            code, out = run_stub(script, SCENE=self.scene, HERO="LOGO-Badg")
            self.assertEqual(code, 3, script + out)
            self.assertIn("Closest names: LOGO-Badge", out, script)
            self.assertNotIn("render", out.lower().replace("renderbasedraw", ""), script)

    def test_missing_hero_exits_2(self):
        code, out = run_stub("teardown_readout.py", SCENE=self.scene)
        self.assertEqual(code, 2, out)
        self.assertIn("HERO is required", out)

    def test_missing_scene_exits_4(self):
        code, out = run_stub("teardown_readout.py", SCENE="/no/such/scene.c4d", HERO="x")
        self.assertEqual(code, 4, out)

    def test_wrong_part_exits_3(self):
        code, out = run_stub("teardown_readout.py", SCENE=self.scene, HERO="LOGO-Badge", PARTS="Fill,Fill Yelow")
        self.assertEqual(code, 3, out)
        self.assertIn("Fill Yellow", out)

    def test_bad_cut_exits_2(self):
        code, out = run_stub("teardown_readout.py", SCENE=self.scene, HERO="LOGO-Badge", CUTS="z=4", FRAME="0")
        self.assertEqual(code, 2, out)

    def test_stub_stands_in_for_c4d(self):
        code, out = run_stub("teardown_readout.py", SCENE=self.scene, HERO="LOGO-Badg")
        self.assertTrue(os.path.isfile(os.path.join(STUB, "c4d.py")))
        self.assertEqual(code, 3, out)                      # the stub's scene answered the name lookup

    def test_arguments_on_the_command_line(self):
        e = {k: v for k, v in os.environ.items() if not k.startswith(("SCENE", "HERO", "OUT", "PYTHON"))}
        e.update({"PYTHONPATH": STUB})
        out_dir = os.path.join(os.environ["HOME"], "argv_out")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "teardown_readout.py"), "SCENE=" + self.scene,
                            "HERO=LOGO-Badg", "OUT=" + out_dir], capture_output=True, text=True, env=e, timeout=60)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("Closest names: LOGO-Badge", r.stdout)

    def test_missing_out_exits_2(self):
        code, out = run_stub("teardown_readout.py", SCENE=self.scene, HERO="LOGO-Badge", OUT="")
        self.assertEqual(code, 2, out)
        self.assertIn("OUT is required", out)

    def test_out_in_the_scene_folder_exits_2(self):
        code, out = run_stub("closeup.py", SCENE=self.scene, HERO="LOGO-Badge", OUT=STUB)
        self.assertEqual(code, 2, out)
        self.assertIn("scene's own folder", out)

    def test_out_inside_the_scene_folder_exits_2(self):
        code, out = run_stub("closeup.py", SCENE=self.scene, HERO="LOGO-Badge", OUT=os.path.join(STUB, "teardown"))
        self.assertEqual(code, 2, out)
        self.assertIn("scene's own folder or inside it", out)
        self.assertFalse(os.path.exists(os.path.join(STUB, "teardown")))

    def test_plain_python_without_c4d_exits_2(self):
        for script in ("closeup.py", "light_solo.py", "teardown_readout.py"):
            e = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
            r = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, script)],
                               capture_output=True, text=True, env=e, timeout=60)
            self.assertEqual(r.returncode, 2, script + ": " + r.stdout + r.stderr)
            self.assertIn("run this with Cinema 4D's c4dpy", r.stdout + r.stderr)

    def test_bad_mode_exits_2(self):
        code, out = run_stub("closeup.py", SCENE=self.scene, HERO="LOGO-Badge", MODE="glossy")
        self.assertEqual(code, 2, out)


def fake_readout():
    prof = {"H mid y=0": {"plate": [[0.0, -5.0, 30.0], [2.0, -5.0, 30.0]], "cap": [[0.0, -9.0, -5.0]]},
            "V mid x=0": {"plate": [[0.0, -5.2, 30.0]], "cap": [[0.0, -8.0, -5.0]]}}
    ranges = td_core.section_ranges(prof, -5.0)
    t, d = td_core.tallest_and_deepest(ranges)
    per = [{"f": f, "face_angle_deg": abs(10 - f) * 3.0, "hero_screen_width": 0.3 + f / 100, "cam_to_hero": 900 - f}
           for f in range(0, 20)]
    return {"meta": {"frames": [0, 19]},
            "sections": {"frame": 10, "base_part": "plate", "base_face_z": -5.0, "profiles": prof, "ranges": ranges,
                         "tallest": t, "deepest": d},
            "motion": {"per_frame": per, "fps": 60, "camera": "Camera", "most_square_frame": 10},
            "lights": {"frame": 10, "lights": [
                {"obj": "rig > Key", "enabled": True, "hero_local_pos": [0, -100, -400], "energy": 2.5},
                {"obj": "rig > Dome", "enabled": True, "dome": True, "hero_local_pos": [0, 0, 0], "energy": 1.0}]}}


class Boards(unittest.TestCase):
    def run_board(self, board, R, *extra):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "teardown_readout.json")
            with open(p, "w") as fh:
                json.dump(R, fh)
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "diagrams.py"), board, p] + list(extra),
                               capture_output=True, text=True, timeout=120)
            made = sorted(f for f in os.listdir(d) if f.endswith(".png"))
        return r.returncode, r.stdout + r.stderr, made

    def setUp(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow not installed in this python")

    def test_sections_pass_and_fail(self):
        code, out, made = self.run_board("sections", fake_readout())
        self.assertEqual(code, 0, out)
        self.assertEqual(made, ["depth_sections.png"])
        self.assertIn("tallest cap", out)
        R = fake_readout()
        R["sections"]["tallest"] = "plate"                  # a readout that disagrees with its own profiles
        code, out, _ = self.run_board("sections", R)
        self.assertEqual(code, 1, out)

    def test_motion_pass_and_fail(self):
        code, out, _ = self.run_board("motion", fake_readout(), "--marks", "5:keys land")
        self.assertEqual(code, 0, out)
        R = fake_readout()
        R["meta"]["frames"] = [0, 35]                       # board covers fewer frames than the scene
        code, out, _ = self.run_board("motion", R)
        self.assertEqual(code, 1, out)

    def test_lights(self):
        code, out, made = self.run_board("lights", fake_readout())
        self.assertEqual(code, 0, out)
        self.assertIn("1 lights drawn, 1 domes", out)

    def test_missing_section_is_bad_input(self):
        R = fake_readout()
        R["sections"] = {"skipped": "no geometry"}
        code, out, _ = self.run_board("sections", R)
        self.assertEqual(code, 2, out)


class SoloSumCli(unittest.TestCase):
    def test_folder_pass_fail_and_bad_input(self):
        script = os.path.join(SCRIPTS, "solo_sum.py")
        a, b, n = [0.2, 0.4, 0.1] * 4, [0.1, 0.0, 0.3] * 4, [0.05] * 12
        with tempfile.TemporaryDirectory() as d:
            write_f32(os.path.join(d, "solo_00_key.f32"), 2, 2, [x + z for x, z in zip(a, n)])
            write_f32(os.path.join(d, "solo_01_rim.f32"), 2, 2, [x + z for x, z in zip(b, n)])
            write_f32(os.path.join(d, "none.f32"), 2, 2, n)
            write_f32(os.path.join(d, "all.f32"), 2, 2, [x + y + z for x, y, z in zip(a, b, n)])
            r = subprocess.run([sys.executable, script, d], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertTrue(os.path.isfile(os.path.join(d, "solo_sum.json")))
            os.remove(os.path.join(d, "solo_01_rim.f32"))      # a light missing from the solos
            r = subprocess.run([sys.executable, script, d], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1, r.stdout)
            os.remove(os.path.join(d, "all.f32"))
            r = subprocess.run([sys.executable, script, d], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 2, r.stdout)

    def test_old_solos_in_a_reused_folder_are_ignored(self):
        script = os.path.join(SCRIPTS, "solo_sum.py")
        a, n = [0.2, 0.4, 0.1] * 4, [0.05] * 12
        with tempfile.TemporaryDirectory() as d:
            write_f32(os.path.join(d, "solo_00_key.f32"), 2, 2, [x + z for x, z in zip(a, n)])
            write_f32(os.path.join(d, "solo_07_oldrun.f32"), 2, 2, [0.9] * 12)   # left from an earlier run
            write_f32(os.path.join(d, "none.f32"), 2, 2, n)
            write_f32(os.path.join(d, "all.f32"), 2, 2, [x + z for x, z in zip(a, n)])
            r = subprocess.run([sys.executable, script, d], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1, r.stdout)                      # without the list, the old file joins
            with open(os.path.join(d, "light_solo.txt"), "w") as fh:
                fh.write("light 00_key | on=True\nsolo_00_key ok=True 1.0s\nnone ok=True 1.0s\n")
            r = subprocess.run([sys.executable, script, d], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("ignoring 1 solo file", r.stdout)


class Constants(unittest.TestCase):
    def test_prefix_wins(self):
        rows = [["CAPSANDBEVELS_STARTBEVEL_TYPE", "OUTLINEMAT_GROUP_OPACITY_LENGTH"],
                ["CAPSANDBEVELS_STARTBEVEL_OFFSET", "OUTLINEMAT_GROUP_OPACITY_FROMEDGE"],
                ["CAPSANDBEVELS_CAP_ENABLE_START", "REDSHIFT_OBJECT_VISIBILITY_OVERRIDE"],
                ["EXTRUDEOBJECT_MOVE"]]
        self.assertEqual(td_core.pick_constants(rows[0], rows), "CAPSANDBEVELS_STARTBEVEL_TYPE")
        self.assertEqual(td_core.pick_constants(["A_X", "B_Y"], [["A_X", "B_Y"]]), "A_X/B_Y")
        self.assertEqual(td_core.pick_constants([], rows), "")

if __name__ == "__main__":
    unittest.main()
