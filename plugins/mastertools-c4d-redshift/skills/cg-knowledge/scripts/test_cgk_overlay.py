#!/usr/bin/env python3
"""Overlay tests for cgk.py: extra card folders searched on top of the base.

Builds a throwaway base (with a copy of the bundled kb.py) and overlay folders,
points HOME at a temp folder holding .config/cg-knowledge/dir, and runs cgk.py.
No network, nothing read from the real home folder. Run: python3 -I test_cgk_overlay.py
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
CGK = HERE / "cgk.py"
KB = HERE.parents[2] / "knowledge" / "scripts" / "kb.py"

CARD = """---
id: {id}
title: {title}
domain: {domain}
tags: [{tags}]
status: {status}
confidence: medium
decay: slow
read: 2026-01-01
recheck_by: 2099-01-01
sources: [test]
conflicts: none
feeds: [test-skill]
---
{body}
"""

BASE_CARDS = [
    ("lighting", "light-area-soft-shadows", "Area lights give soft shadows", "light, shadow, area",
     "Bigger area light, softer shadow edge.", "V"),
    ("lighting", "light-rim-separates-subject", "A rim light separates the subject", "light, rim",
     "Rim light from behind lifts the edge off a dark ground.", "V"),
    ("lookdev", "glass-ior-near-one-vanishes", "Glass with IOR near 1 vanishes", "glass, ior",
     "At IOR 1 the glass shows no bend; 1.5 reads as glass.", "V"),
    ("motion", "ease-out-reads-as-braking", "An ease-out reads as braking", "ease, motion",
     "Speed falls to zero at the end, so the move reads as braking.", "U"),
]

OVERLAY_CARDS = [
    ("lighting", "private-shadow-catcher-note", "A private note on shadow catchers", "shadow, catcher",
     "Private overlay card body about a shadow catcher.", "V"),
    ("lookdev", "glass-ior-near-one-vanishes", "Overlay copy of the glass card", "glass, ior",
     "Overlay body that must lose to the base card.", "V"),
    ("motion", "private-hold-frames", "Private hold-frame rule", "hold, frames",
     "Hold the last frame a beat before the cut.", "V2"),
]

QUERIES = [["light", "shadow"], ["glass", "ior"], ["ease"], ["rim", "subject", "edge"], ["nothing-matches-this"]]


def write_cards(root, cards):
    (root / "cards").mkdir(parents=True, exist_ok=True)
    for domain, cid, title, tags, body, status in cards:
        (root / "cards" / domain).mkdir(exist_ok=True)
        (root / "cards" / domain / f"{cid}.md").write_text(
            CARD.format(id=cid, title=title, domain=domain, tags=tags, body=body, status=status), encoding="utf-8")


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.base = self.tmp / "base"
        (self.base / "scripts").mkdir(parents=True)
        shutil.copy(KB, self.base / "scripts" / "kb.py")
        write_cards(self.base, BASE_CARDS)
        self.overlay = self.tmp / "private-cards"
        write_cards(self.overlay, OVERLAY_CARDS)
        self.empty = self.tmp / "empty-overlay"
        (self.empty / "cards").mkdir(parents=True)
        self.home = self.tmp / "home"
        (self.home / ".config" / "cg-knowledge").mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def set_dir(self, *lines):
        (self.home / ".config" / "cg-knowledge" / "dir").write_text("\n".join(str(x) for x in lines) + "\n", encoding="utf-8")

    def run_cgk(self, *args, overlays_env=None):
        env = {k: v for k, v in os.environ.items() if k not in ("CG_KNOWLEDGE_DIR", "CG_KNOWLEDGE_OVERLAYS")}
        env["HOME"] = str(self.home)
        if overlays_env is not None:
            env["CG_KNOWLEDGE_OVERLAYS"] = overlays_env
        p = subprocess.run([sys.executable, "-I", str(CGK), *args], env=env, capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr

    def test_1_no_overlay_lines_match_an_empty_overlay(self):
        self.set_dir(self.base)
        plain = [self.run_cgk("find", *q) for q in QUERIES]
        code, where, _ = self.run_cgk("where")
        self.assertEqual(code, 0)
        self.assertNotIn("overlay", where)

        self.set_dir(self.base, self.empty)
        code, where, _ = self.run_cgk("where")
        self.assertIn("overlay [empty-overlay]", where)
        self.assertIn("0 cards", where)
        with_empty = [self.run_cgk("find", *q) for q in QUERIES]
        for q, a, b in zip(QUERIES, plain, with_empty):
            self.assertEqual(a[:2], b[:2], f"find {' '.join(q)} differs with an empty overlay")
        self.assertEqual(plain[-1][0], 1)

    def test_2_overlay_card_shows_in_find_show_and_grade(self):
        for how in ("dir file", "env var"):
            with self.subTest(how=how):
                if how == "dir file":
                    self.set_dir(self.base, self.overlay)
                    env = None
                else:
                    self.set_dir(self.base)
                    env = f"{self.overlay}:"
                code, out, _ = self.run_cgk("find", "catcher", overlays_env=env)
                self.assertEqual(code, 0)
                self.assertIn("private-shadow-catcher-note", out)
                self.assertIn("[private-cards]", out)
                code, out, _ = self.run_cgk("show", "private-shadow-catcher-note", overlays_env=env)
                self.assertEqual(code, 0)
                self.assertIn("=== [private-cards] cards/lighting/private-shadow-catcher-note.md", out)
                self.assertIn("Private overlay card body", out)
                code, out, _ = self.run_cgk("grade", "private-shadow-catcher-note", "private-hold-frames", overlays_env=env)
                self.assertEqual(code, 0)
                self.assertTrue(out.startswith("EVIDENCE   private-shadow-catcher-note [private-cards]"), out)
                self.assertIn("TO-VERIFY  private-hold-frames [private-cards]", out)
                code, out, _ = self.run_cgk("where", overlays_env=env)
                self.assertIn("overlay [private-cards]", out)
                self.assertIn("3 cards", out)

    def test_3_id_clash_base_wins_and_where_says_so(self):
        self.set_dir(self.base, self.overlay)
        code, out, _ = self.run_cgk("where")
        self.assertEqual(code, 0)
        self.assertIn("id clash: glass-ior-near-one-vanishes is in [private-cards] and in the base; the base wins", out)
        code, out, _ = self.run_cgk("show", "glass-ior-near-one-vanishes")
        self.assertIn("At IOR 1 the glass shows no bend", out)
        self.assertNotIn("must lose", out)
        code, out, _ = self.run_cgk("find", "glass", "ior", "--all")
        self.assertEqual(out.count("glass-ior-near-one-vanishes ·"), 1, out)
        self.assertNotIn("Overlay copy", out)

    def test_4_missing_overlay_warns_and_base_still_searched(self):
        gone = self.tmp / "not-here"
        self.set_dir(self.base, gone)
        code, out, err = self.run_cgk("find", "glass", "ior")
        self.assertEqual(code, 0)
        self.assertIn("glass-ior-near-one-vanishes", out)
        self.assertIn("not-here", err)
        self.assertIn("skipped", err)
        code, out, err = self.run_cgk("where")
        self.assertEqual(code, 0)
        self.assertIn("4 cards", out)
        self.assertIn("not-here", err)

    def test_5_same_folder_name_gets_a_parent_tag(self):
        a, b = self.tmp / "a" / "x", self.tmp / "b" / "x"
        write_cards(a, [OVERLAY_CARDS[0]])
        write_cards(b, [("motion", "only-in-b", "Only in b", "beta", "Card only in the second folder.", "V")])
        self.set_dir(self.base, a, b)
        code, out, _ = self.run_cgk("where")
        self.assertIn("overlay [x]", out)
        self.assertIn("overlay [b/x]", out)
        code, out, _ = self.run_cgk("find", "beta")
        self.assertIn("only-in-b", out)
        self.assertIn("[b/x]", out)

    def test_6_repeated_id_inside_one_overlay_keeps_both_no_self_clash(self):
        dup = self.tmp / "dup"
        write_cards(dup, [("lighting", "twin-card", "Twin one", "twin", "First twin body.", "V"),
                          ("motion", "twin-card", "Twin two", "twin", "Second twin body.", "V")])
        self.set_dir(self.base, dup)
        code, out, _ = self.run_cgk("where")
        self.assertNotIn("id clash", out)
        code, out, _ = self.run_cgk("find", "twin", "--all")
        self.assertEqual(out.count("twin-card ·"), 2, out)

    def test_7_unreadable_overlay_card_is_skipped(self):
        bad = self.overlay / "cards" / "lighting" / "broken.md"
        bad.write_bytes(b"---\nid: broken\ntitle: \xff\xfe bad\n---\nbody \xff\n")
        self.set_dir(self.base, self.overlay)
        for args in (["find", "glass", "ior"], ["where"], ["feeds"], ["find", "catcher"]):
            code, out, err = self.run_cgk(*args)
            self.assertEqual(code, 0, (args, err))
            self.assertNotIn("Traceback", err)
            self.assertIn("skipped unreadable card", err)
        self.assertIn("private-shadow-catcher-note", out)

    def test_8_relative_overlay_path_is_skipped(self):
        self.set_dir(self.base, "private-cards")
        p = subprocess.run([sys.executable, "-I", str(CGK), "where"], cwd=self.tmp, capture_output=True, text=True,
                           env={**{k: v for k, v in os.environ.items() if k not in ("CG_KNOWLEDGE_DIR", "CG_KNOWLEDGE_OVERLAYS")},
                                "HOME": str(self.home)})
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("overlay [", p.stdout)
        self.assertIn("not an absolute path", p.stderr)


class BundledParityTest(unittest.TestCase):
    """The merged ranking must print what the bundled kb.py prints, on the real bundled base."""

    QUERIES = [["glass", "ior"], ["fireflies", "clamp"], ["render", "farm", "gpu", "price"], ["--all", "glass"],
               ["no-card-has-this-word-zzq"]]

    def test_bundled_find_matches_with_an_empty_overlay(self):
        base = HERE.parents[2] / "knowledge"
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / "empty" / "cards").mkdir(parents=True)
            (tmp / "home").mkdir()
            env = {k: v for k, v in os.environ.items() if k not in ("CG_KNOWLEDGE_DIR", "CG_KNOWLEDGE_OVERLAYS")}
            env.update(HOME=str(tmp / "home"), CG_KNOWLEDGE_DIR=str(base))
            for q in self.QUERIES:
                plain = subprocess.run([sys.executable, "-I", str(CGK), "find", *q], env=env, capture_output=True, text=True)
                merged = subprocess.run([sys.executable, "-I", str(CGK), "find", *q],
                                        env={**env, "CG_KNOWLEDGE_OVERLAYS": str(tmp / "empty")},
                                        capture_output=True, text=True)
                self.assertEqual((plain.returncode, plain.stdout), (merged.returncode, merged.stdout),
                                 f"find {' '.join(q)} differs between kb.py and the merged ranking")
                self.assertTrue(plain.stdout.strip())


if __name__ == "__main__":
    unittest.main()
