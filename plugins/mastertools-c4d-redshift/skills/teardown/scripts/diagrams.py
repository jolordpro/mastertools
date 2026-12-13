"""diagrams.py: teardown boards from the readout JSON (teardown steps 3, 6). python3 + PIL, no Cinema 4D.

  python3 diagrams.py sections <teardown_readout.json> [--out DIR]
  python3 diagrams.py motion   <teardown_readout.json> [--out DIR] [--marks "15:glint starts,21:square to camera"]
  python3 diagrams.py lights   <teardown_readout.json> [--out DIR]

sections  depth_sections.png: every part's height above the base face along each cut line.
          Check: the parts the board draws tallest and deepest, and their numbers, equal the readout's ranges.
motion    motion_curves.png: hero face angle, screen width and camera distance per frame, with marked beats.
          Check: the board's frame range equals the scene's frame range in the readout.
lights    light_rig.png: lights round the hero from above and from the side, labelled with energy.
          Check: every enabled light in the readout is drawn.
Exit 0 pass, 1 the board's check failed, 2 bad input. Boards go beside the JSON unless --out is given.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import td_core  # noqa: E402

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:                       # pragma: no cover
    Image = None

BG, FG, DIM, GRID = (22, 22, 24), (232, 232, 232), (120, 120, 126), (48, 48, 54)
PALETTE = [(232, 176, 40), (90, 200, 255), (255, 110, 90), (130, 230, 140), (200, 160, 255), (245, 245, 245),
           (255, 160, 200), (120, 220, 220), (180, 180, 120), (150, 150, 255), (255, 210, 120), (160, 160, 170)]


def font(size):
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.isfile(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def board_sections(R, out):
    S = R.get("sections") or {}
    if "profiles" not in S:
        print("diagrams: readout has no sections (%s)" % S.get("skipped", "section missing"))
        return 2
    face = S.get("base_face_z")
    if face is None:
        print("diagrams: readout sections have no base face")
        return 2
    prof = S["profiles"]
    parts = sorted({p for cut in prof.values() for p in cut})
    col = {p: PALETTE[i % len(PALETTE)] for i, p in enumerate(parts)}
    allh = [face - v for cut in prof.values() for rows in cut.values() for _, f, b in rows for v in (f, b)]
    allx = [x for cut in prof.values() for rows in cut.values() for x, _, _ in rows]
    zmin, zmax = max(min(allh), -40.0), max(allh) + 2
    xlo, xhi = min(allx) - 4, max(allx) + 4
    W = 1800
    ph = 300
    H = 120 + ph * len(prof) + 40
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((30, 20), "Cut through the hero: height of each part above the base face (%s), frame %s"
           % (S.get("base_part"), S.get("frame")), fill=FG, font=font(28))
    drawn = {}
    for r, (cut, cparts) in enumerate(prof.items()):
        top, x0, x1 = 90 + r * ph, 120, W - 360

        def sy(h, top=top):
            return top + ph - 40 - (h - zmin) / (zmax - zmin) * (ph - 70)

        def sx(x):
            return x0 + (x - xlo) / (xhi - xlo) * (x1 - x0)
        d.text((30, top), cut, fill=FG, font=font(22))
        step = 10 if zmax - zmin < 80 else 50
        for h in range(int(math.floor(zmin / step) * step), int(zmax) + 1, step):
            d.line([(x0, sy(h)), (x1, sy(h))], fill=GRID)
            d.text((x0 - 60, sy(h) - 10), "%+d" % h, fill=DIM, font=font(16))
        d.line([(x0, sy(0)), (x1, sy(0))], fill=(110, 110, 120), width=2)
        for p in parts:
            rows = cparts.get(p)
            if not rows:
                continue
            c = col[p]
            prev = None
            for x, f, b in rows:
                hf, hb = face - f, face - b
                dr = drawn.setdefault(p, {"front_min": f, "back_max": b})
                dr["front_min"], dr["back_max"] = min(dr["front_min"], f), max(dr["back_max"], b)
                d.line([(sx(x), sy(max(hb, zmin))), (sx(x), sy(min(hf, zmax)))], fill=tuple(int(v * 0.35) for v in c), width=3)
                pt = (sx(x), sy(min(hf, zmax)))
                if prev and abs(pt[0] - prev[0]) < 14:
                    d.line([prev, pt], fill=c, width=3)
                prev = pt
    ly = 100
    for p in parts:
        d.rectangle([W - 330, ly, W - 310, ly + 18], fill=col[p])
        d.text((W - 300, ly - 2), p[-34:], fill=FG, font=font(17))
        ly += 28
    d.text((W - 330, ly + 10), "bright line = front face\ndark fill = solid depth", fill=DIM, font=font(16))
    path = os.path.join(out, "depth_sections.png")
    im.save(path)
    # the check: the board drew the same extremes the readout reports
    for p in drawn:
        drawn[p]["depth"] = round(drawn[p]["back_max"] - drawn[p]["front_min"], 3)
    tallest, deepest = td_core.tallest_and_deepest(drawn)
    rng = S.get("ranges", {})
    errs = []
    if (tallest, deepest) != (S.get("tallest"), S.get("deepest")):
        errs.append("board tallest/deepest %s/%s vs readout %s/%s" % (tallest, deepest, S.get("tallest"), S.get("deepest")))
    for p, v in drawn.items():
        if p not in rng or abs(rng[p]["front_min"] - v["front_min"]) > 1e-3 or abs(rng[p]["back_max"] - v["back_max"]) > 1e-3:
            errs.append("part %s: board range differs from readout" % p)
    if set(rng) - set(drawn):
        errs.append("readout parts not drawn: %s" % sorted(set(rng) - set(drawn)))
    print("board: %s" % path)
    if errs:
        print("SECTIONS CHECK FAILED: " + "; ".join(errs))
        return 1
    print("sections check: tallest %s (%.2f above the base), deepest %s (%.2f deep) match the readout: PASS"
          % (tallest, face - drawn[tallest]["front_min"], deepest, drawn[deepest]["depth"]))
    return 0


def num(v):
    """Plain numbers: 1260 not 1.26e+03."""
    return "%.0f" % v if abs(v) >= 100 else "%.3g" % v


def parse_marks(text):
    out = []
    for m in [x for x in (text or "").split(",") if x.strip()]:
        f, _, t = m.partition(":")
        out.append((float(f), t.strip()))
    return out


def board_motion(R, out, marks):
    M = R.get("motion") or {}
    per = M.get("per_frame") or []
    if not per:
        print("diagrams: readout has no motion (%s)" % M.get("skipped", "section missing"))
        return 2
    f0, f1 = R["meta"]["frames"]
    frames = [r["f"] for r in per]
    W, H = 1600, 760
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((30, 20), "Motion, frames %d to %d at %s fps (camera %s)" % (frames[0], frames[-1], M.get("fps"), M.get("camera")),
           fill=FG, font=font(28))
    x0, x1, y0, y1 = 110, W - 60, 190, H - 70
    span = max(1, frames[-1] - frames[0])

    def sx(f):
        return x0 + (f - frames[0]) / span * (x1 - x0)
    step = max(1, span // 12)
    for f in range(frames[0], frames[-1] + 1, step):
        d.line([(sx(f), y0), (sx(f), y1)], fill=GRID)
        d.text((sx(f) - 8, y1 + 10), str(f), fill=DIM, font=font(16))
    series = []
    for key, name, c in (("face_angle_deg", "hero face angle to camera", (255, 190, 60)),
                         ("hero_screen_width", "hero width on screen (share of frame)", (90, 200, 255)),
                         ("cam_to_hero", "camera distance to hero", (180, 255, 140))):
        ys = [r.get(key) for r in per]
        if any(v is None for v in ys):
            continue
        lo, hi = min(ys), max(ys)
        series.append(("%s  %s to %s" % (name, num(lo), num(hi)), [(v - lo) / (hi - lo) if hi > lo else 0.5 for v in ys], c))
    for i, (name, ys, c) in enumerate(series):
        d.line([(sx(f), y1 - v * (y1 - y0)) for f, v in zip(frames, ys)], fill=c, width=4)
        d.rectangle([x0 + 10, 84 + i * 30, x0 + 28, 100 + i * 30], fill=c)
        d.text((x0 + 38, 80 + i * 30), name, fill=FG, font=font(18))
    sq = M.get("most_square_frame")
    if sq is not None and not any(abs(f - sq) < 0.5 for f, _ in marks):
        marks = marks + [(sq, "most square to camera")]
    for i, (f, t) in enumerate(sorted(marks)):
        d.line([(sx(f), y0), (sx(f), y1)], fill=(160, 160, 170))
        d.text((sx(f) + 4, y0 + 4 + i * 20), t, fill=DIM, font=font(15))
    path = os.path.join(out, "motion_curves.png")
    im.save(path)
    print("board: %s" % path)
    if (frames[0], frames[-1]) != (f0, f1) or len(frames) != f1 - f0 + 1:
        print("MOTION CHECK FAILED: board frames %d-%d (%d) vs scene %d-%d" % (frames[0], frames[-1], len(frames), f0, f1))
        return 1
    print("motion check: board frames %d-%d equal the scene's: PASS" % (f0, f1))
    return 0


def short(path, n=42):
    """The last two names of an object path, so 'LIGHT.1 > RS Area Light' and 'LIGHT.2 > RS Area Light' differ."""
    return " > ".join(path.split(" > ")[-2:])[-n:]


def light_colour(l):
    if not l.get("enabled"):
        return (90, 90, 90)
    return (255, int(min(255, 90 + (l.get("energy") or 0) * 70)), 80)


def board_lights(R, out):
    L = (R.get("lights") or {}).get("lights")
    if not L:
        print("diagrams: readout has no lights")
        return 2
    W, H = 1760, 820
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.text((30, 20), "Lights round the hero at frame %s (hero space; camera side = -z)" % R["lights"].get("frame"),
           fill=FG, font=font(26))
    rig = [(i, l) for i, l in enumerate(L) if not l.get("dome")]
    far = max([abs(v) for _, l in rig for v in l["hero_local_pos"]] or [1.0]) or 1.0
    s = 260.0 / far
    drawn = set()
    for title, ox, proj in (("from above (x across, toward camera = down)", 0, lambda p: (p[0], -p[2])),
                            ("from the side (toward camera = left, y up)", 620, lambda p: (p[2], p[1]))):
        cx, cy = ox + 310, 450
        d.text((ox + 30, 70), title, fill=DIM, font=font(18))
        d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=(232, 176, 40))
        spots = {}                                      # lights that land on one dot share a label: "4,5"
        for n, (i, l) in enumerate(rig, 1):
            q = proj(l["hero_local_pos"])
            x, y = cx + q[0] * s, cy - q[1] * s
            spots.setdefault((round(x / 12), round(y / 12)), []).append((n, i, l, x, y))
        for group in spots.values():
            n, i, l, x, y = group[0]
            on = any(g[2].get("enabled") for g in group)
            d.line([(x, y), (cx, cy)], fill=(70, 70, 80))
            d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=BG, outline=light_colour(l), width=3)
            label = ",".join(str(g[0]) for g in group)
            d.text((x - 4 if len(label) == 1 else x + 16, y - 9), label, fill=FG if on else DIM, font=font(15))
            drawn.update(g[1] for g in group)
    kx, ky = 1250, 70
    d.text((kx, ky), "key  (number = intensity x 2^EV)", fill=DIM, font=font(18))
    for n, (i, l) in enumerate(rig, 1):
        e = l.get("energy")
        on = bool(l.get("enabled"))
        y = ky + 34 + (n - 1) * 26
        d.text((kx, y), "%2d  %s" % (n, "" if e is None else "%.2f" % e), fill=light_colour(l), font=font(16))
        d.text((kx + 80, y), short(l["obj"]) + ("" if on else "  (off)"), fill=FG if on else DIM, font=font(16))
    domes = [l["obj"] for l in L if l.get("dome")]
    d.text((30, H - 40), "Energy is raw: valid only with Normalize off. Domes not drawn: %s"
           % (", ".join(domes) or "none"), fill=DIM, font=font(16))
    path = os.path.join(out, "light_rig.png")
    im.save(path)
    print("board: %s" % path)
    missing = [l["obj"] for i, l in enumerate(L) if l.get("enabled") and not l.get("dome") and i not in drawn]
    if missing:
        print("LIGHTS CHECK FAILED: not drawn: %s" % missing)
        return 1
    print("lights check: %d lights drawn, %d domes listed: PASS" % (len(drawn), len(domes)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("board", choices=("sections", "motion", "lights"))
    ap.add_argument("readout")
    ap.add_argument("--out")
    ap.add_argument("--marks", help='beats to mark, e.g. "15:glint starts,20:keys land"')
    a = ap.parse_args(argv)
    if Image is None:
        print("diagrams: needs Pillow (pip install pillow); run it with the python3 that has Pillow (python3 -I hides user installs)")
        return 2
    try:
        with open(a.readout, encoding="utf-8") as fh:
            R = json.load(fh)
        marks = parse_marks(a.marks)
    except (OSError, ValueError) as e:
        print("diagrams: bad input: %s" % e)
        return 2
    out = a.out or os.path.dirname(os.path.abspath(a.readout))
    os.makedirs(out, exist_ok=True)
    if a.board == "sections":
        return board_sections(R, out)
    if a.board == "motion":
        return board_motion(R, out, marks)
    return board_lights(R, out)


if __name__ == "__main__":
    sys.exit(main())
