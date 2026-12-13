"""td_core.py: pure-Python helpers for the teardown scripts. No Cinema 4D import, so tests run anywhere.

Points are plain (x, y, z) tuples in the hero's own space (camera side = -z, as C4D logos usually face).
"""
import difflib
import math
import struct


# ---- names -----------------------------------------------------------------------------------------------------
def suggest(name, choices, n=5):
    """Closest object names to a wrong one, for a clean 'not found' message."""
    return difflib.get_close_matches(name, sorted(set(choices)), n=n, cutoff=0.4)


def not_found_message(kind, name, choices):
    near = suggest(name, choices)
    msg = "%s '%s' not found in the scene." % (kind, name)
    if near:
        msg += " Closest names: " + ", ".join(near)
    return msg


# ---- geometry --------------------------------------------------------------------------------------------------
def bbox(points):
    """(min, max) corners of a point list, or None when empty."""
    if not points:
        return None
    xs, ys, zs = zip(*points)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def centre(box):
    lo, hi = box
    return tuple((a + b) / 2.0 for a, b in zip(lo, hi))


def densify(poly, step=1.5):
    """Points along a polygon's edges, every `step` units (trap 1: big flat faces need edge samples)."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        length = math.dist(a, b)
        k = max(1, int(length / step))
        for j in range(k):
            t = j / float(k)
            out.append(tuple(a[c] + (b[c] - a[c]) * t for c in range(3)))
    return out


def auto_cuts(box, n=3):
    """Three cut lines through the hero's box: two horizontal (at 50% and 25% height) and one vertical (centre)."""
    (x0, y0, _), (x1, y1, _) = box
    cuts = [("H mid y=%.1f" % ((y0 + y1) / 2), "y", (y0 + y1) / 2),
            ("H low y=%.1f" % (y0 + (y1 - y0) * 0.25), "y", y0 + (y1 - y0) * 0.25),
            ("V mid x=%.1f" % ((x0 + x1) / 2), "x", (x0 + x1) / 2)]
    return cuts[:n]


def parse_cuts(text):
    """'y=23,y=-110,x=-10' -> [(label, axis, value)]."""
    out = []
    for part in [p.strip() for p in text.split(",") if p.strip()]:
        axis, _, v = part.partition("=")
        axis = axis.strip().lower()
        if axis not in ("x", "y"):
            raise ValueError("cut '%s': use x=<value> or y=<value>" % part)
        out.append(("%s %s=%s" % ("H" if axis == "y" else "V", axis, v.strip()), axis, float(v)))
    return out


def section(points, axis, value, band=1.2, bin_size=2.0):
    """Depth profile along one cut line: [[position, front z, back z], ...] sorted by position.
    Front = smallest z (nearest the camera), back = largest z."""
    bins = {}
    for x, y, z in points:
        if abs((y if axis == "y" else x) - value) > band:
            continue
        k = int(math.floor((x if axis == "y" else y) / bin_size))
        f, b = bins.get(k, (1e18, -1e18))
        bins[k] = (min(f, z), max(b, z))
    return [[k * bin_size, round(f, 3), round(b, 3)] for k, (f, b) in sorted(bins.items())]


def base_face(points, step=0.1):
    """The flat front face of a base part: the most common front z (binned), not the extreme bevel tip."""
    counts = {}
    for _, _, z in points:
        k = round(z / step)
        counts[k] = counts.get(k, 0) + 1
    if not counts:
        return None
    lo = min(counts)                       # the front-most populated bins
    near = {k: c for k, c in counts.items() if k - lo <= 50}   # within 5 units of the front
    return max(near, key=lambda k: (near[k], -k)) * step


def section_ranges(sections, face=None):
    """Per part: deepest back z and front-most z over every cut. Height above `face` = face - z (camera at -z)."""
    out = {}
    for cut in sections.values():
        for part, rows in cut.items():
            for _, f, b in rows:
                r = out.setdefault(part, {"front_min": f, "back_max": b})
                r["front_min"] = min(r["front_min"], f)
                r["back_max"] = max(r["back_max"], b)
    for r in out.values():
        r["depth"] = round(r["back_max"] - r["front_min"], 3)
        if face is not None:
            r["height_top"] = round(face - r["front_min"], 3)
    return out


def tallest_and_deepest(ranges):
    """(tallest part = front-most face, deepest part = biggest front-to-back depth)."""
    if not ranges:
        return None, None
    tallest = min(ranges, key=lambda p: ranges[p]["front_min"])
    deepest = max(ranges, key=lambda p: ranges[p]["depth"])
    return tallest, deepest


# ---- lights, camera, motion ------------------------------------------------------------------------------------
def energy(intensity, ev):
    """Raw light energy = intensity x 2^EV (valid when Normalize is off, trap 7)."""
    return intensity * 2.0 ** ev


def light_angles(rel, aim_at):
    """Azimuth (0 = straight in front, + = hero's right) and elevation of a light seen from the hero."""
    d = [rel[i] - aim_at[i] for i in range(3)]
    dist = math.sqrt(sum(v * v for v in d))
    if dist == 0:
        return 0.0, 0.0, 0.0
    az = math.degrees(math.atan2(d[0], -d[2]))
    el = math.degrees(math.asin(max(-1.0, min(1.0, d[1] / dist))))
    return round(az, 1), round(el, 1), round(dist, 1)


def hfov_deg(focal_mm, aperture_mm=36.0):
    return math.degrees(2 * math.atan(aperture_mm / (2.0 * focal_mm)))


def screen_width(object_width, distance, hfov):
    """Share of the frame width an object of `object_width` fills at `distance`."""
    if distance <= 0:
        return None
    return round(object_width / (2 * distance * math.tan(math.radians(hfov) / 2)), 4)


def face_angle(normal, to_camera):
    """Degrees between the hero's facing direction and the direction to the camera (0 = square to camera)."""
    dot = sum(a * b for a, b in zip(normal, to_camera))
    na = math.sqrt(sum(a * a for a in normal)) or 1.0
    nb = math.sqrt(sum(b * b for b in to_camera)) or 1.0
    return round(math.degrees(math.acos(max(-1.0, min(1.0, dot / (na * nb))))), 2)


def most_square(per_frame):
    """Frame where the hero faces the camera most squarely (trap 17)."""
    rows = [r for r in per_frame if r.get("face_angle_deg") is not None]
    return min(rows, key=lambda r: (r["face_angle_deg"], r["f"]))["f"] if rows else None


def percentiles(values, ps=(5, 50, 95)):
    v = sorted(values)
    if not v:
        return {}
    return {"p%02d" % p: round(v[min(len(v) - 1, len(v) * p // 100)], 3) for p in ps}


# ---- float renders and the solo sum ----------------------------------------------------------------------------
def read_f32(path):
    """The float file render_view writes (td_c4d.py): 'F32 w h\\n' then w*h*3 little-endian floats. Returns (w, h, floats)."""
    with open(path, "rb") as fh:
        head = fh.readline().decode().split()
        if len(head) != 3 or head[0] != "F32":
            raise ValueError("%s: not a teardown F32 file" % path)
        w, h = int(head[1]), int(head[2])
        data = fh.read()
    n = w * h * 3
    if len(data) < n * 4:
        raise ValueError("%s: short file (%d of %d bytes)" % (path, len(data), n * 4))
    return w, h, struct.unpack("<%df" % n, data[:n * 4])


def solo_sum_check(solos, none, full, tol=0.05):
    """Do the one-light renders add up to the full render?
    solos: list of float sequences (same length); none: the every-light-off frame (emission, trap 8) or None;
    full: the all-lights render. Predicted = sum(solos) - (N-1) * none.
    Returns a dict with the relative error of the frame mean, the median per-pixel error on lit pixels, and pass."""
    n = len(solos)
    if n == 0:
        raise ValueError("no solos")
    size = len(full)
    if any(len(s) != size for s in solos) or (none is not None and len(none) != size):
        raise ValueError("solo, none and full renders differ in size")
    pred = [0.0] * size
    for s in solos:
        for i, v in enumerate(s):
            pred[i] += v
    if none is not None and n > 1:
        for i, v in enumerate(none):
            pred[i] -= (n - 1) * v
    mean_full = sum(full) / size
    mean_pred = sum(pred) / size
    rel_mean = abs(mean_pred - mean_full) / mean_full if mean_full > 0 else float("inf")
    lit = sorted(full)[size // 2]                      # pixels brighter than the median are "lit"
    errs = sorted(abs(p - f) / f for p, f in zip(pred, full) if f > max(lit, 1e-4))
    med = errs[len(errs) // 2] if errs else None
    ok = rel_mean <= tol and (med is None or med <= tol * 3)
    res = {"solos": n, "mean_full": round(mean_full, 5), "mean_pred": round(mean_pred, 5),
           "rel_mean_err": round(rel_mean, 4), "median_px_err": None if med is None else round(med, 4),
           "tolerance": tol, "pass": ok}
    if none is not None:
        # Every solo holds the none frame plus one light, so none can't be brighter than the dimmest solo.
        # If it is, something lit the none frame that the solos lack (trap 20: the default light).
        mean_none, dimmest = sum(none) / size, min(sum(s) / size for s in solos)
        if mean_none > dimmest * 1.1 + 1e-4:
            res["note"] = ("none frame (mean %.4f) is brighter than the dimmest solo (%.4f): something lit it "
                           "that the solos lack, likely a default light (trap 20)" % (mean_none, dimmest))
    return res


def pick_constants(cands, all_cands):
    """Fallback when C4D gives no DESC_IDENT. Several constants share one parameter ID; keep the ones whose
    prefix (the text before the first '_') is most common among this object's parameters. A guess: it can pick
    the wrong family (an Extrude once read OUTLINEMAT_* here), so the readout prefers DESC_IDENT. Ties keep up
    to two, joined by '/'."""
    if len(cands) <= 1:
        return "/".join(cands)
    count = {}
    for cs in all_cands:
        for pre in {c.split("_")[0] for c in cs}:
            count[pre] = count.get(pre, 0) + 1
    best = max(count.get(c.split("_")[0], 0) for c in cands)
    return "/".join([c for c in cands if count.get(c.split("_")[0], 0) == best][:2])
