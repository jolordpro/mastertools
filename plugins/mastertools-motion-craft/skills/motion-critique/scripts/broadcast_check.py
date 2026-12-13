#!/usr/bin/env python3
"""Broadcast pass on rendered frames: safe areas, text read time, flash, red flash, pattern,
thin-line shimmer and scroll speed.

Usage:
  broadcast_check.py INPUT [--fps F] [--plate IMG | --alpha] [--text TEXT.json] [--json OUT.json]
INPUT is a video file or a folder of frames (png, jpg, tif, exr, dpx: anything ffmpeg reads).
A folder reads every file with its most common extension, in name order. EXR is taken as
scene-linear and encoded with the sRGB curve on decode; other inputs are taken as already
display-encoded, full-range RGB. Interlaced sources are measured frame by frame, not per field.

  --plate IMG   a background-only frame; anything that differs from it counts as content
                (safe-area check). Use --alpha instead for frames rendered with transparency.
  --text JSON   text blocks: [{"name": "ticker", "text": "..." or "words": 8,
                "in": 12, "out": 96, "box": [x, y, w, h]}]; frames are 0-based, out is
                exclusive, box is in source pixels. Gives read time and title safe.
  --fps F       frame rate for a folder of frames (a video's own rate is read by ffprobe).

With none of --plate, --alpha or --text, title safe is still checked from near-white type on
the last frame. Thin-line shimmer and scroll speed are measured on the second half of the clip.

Prints the Broadcast pass block (each line pass, fail or not run, with the number or the
reason), then details. Exit 0 when nothing failed, 1 when a check failed, 2 on bad input.

This is a screening tool. A pass here is not a certified photosensitive-epilepsy (PSE)
test; broadcasters that require one (Ofcom in the UK, for example) expect a certified tool.
Needs ffmpeg and ffprobe on PATH. Python standard library only.
"""
import argparse
import atexit
import bisect
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

# ---- thresholds (sources: references/broadcast-thresholds.md) -------------------------
TITLE_SAFE = 0.90          # SMPTE ST 2046-1, HD: central 90% of width and height
ACTION_SAFE = 0.93         # SMPTE ST 2046-1, HD: central 93%
PEAK_NITS = 200.0          # ITU-R BT.1702-3: SDR display peak, BT.1886 (gamma 2.4) curve
FLASH_DELTA = 20.0         # BT.1702-3: opposing change of 20 cd/m2 or more is a transition
FLASH_DARK_MAX = 160.0     # BT.1702-3: ... when the darker image is below 160 cd/m2
FLASH_AREA = 0.25          # BT.1702-3: flashing area over 25% of the displayed screen
FLASH_MAX_PER_S = 3        # BT.1702-3: more than 3 flashes in any 1 s fails
RED_SAT = 0.8              # W3C draft (not BT.1702): saturated red is R / (R + G + B) >= 0.8
RED_DELTA = 20.0           # W3C draft: a change in (R - G - B) * 320 over 20 is a red transition
PATTERN_PAIRS = 5          # BT.1702-3 attachment: more than 5 light-dark stripe pairs
PATTERN_AREA_MOVING = 0.25 # ... over 25% of the screen when moving, flashing or reversing
PATTERN_AREA_STILL = 0.40  # ... over 40% when stationary
READ_WPM = 160.0           # DCMP / Ofcom subtitle ceiling, borrowed for graphics (0.375 s a word)
READ_FLOOR_S = 1.0         # judgement: the shortest hold for any text block

FLASH_GRID = (160, 90)     # analysis sizes: flash area is a share, so a small grid is enough
SAFE_GRID = (480, 270)     # 4 px precision at 1920 x 1080
PATTERN_GRID = (480, 270)
CONTENT_DELTA = 24         # 8-bit difference from the plate that counts as content
ALPHA_MIN = 8              # alpha above this counts as content


# ---- pure maths (tested without ffmpeg) -----------------------------------------------
def lin(c8):
    """Full-range 8-bit code value to relative light, 0..1, on the BT.1886 curve (gamma 2.4,
    black 0) that BT.1702-3 assumes. ffmpeg decodes video to full-range RGB first."""
    return (c8 / 255.0) ** 2.4


LIN = [lin(i) for i in range(256)]


def nits(r, g, b):
    return PEAK_NITS * (0.2126 * LIN[r] + 0.7152 * LIN[g] + 0.0722 * LIN[b])


def red_value(r, g, b):
    """(R - G - B) * 320 on linear values, and whether the colour is saturated red."""
    R, G, B = LIN[r], LIN[g], LIN[b]
    s = R + G + B
    sat = s > 0 and R / s >= RED_SAT
    return (R - G - B) * 320.0 if sat else 0.0, sat


def safe_box(w, h, share):
    mx, my = w * (1 - share) / 2, h * (1 - share) / 2
    return mx, my, w - mx, h - my


def box_vs_safe(box, w, h, share):
    """box (x0, y0, x1, y1) in source px. Returns dict of edges that cross, px over."""
    sx0, sy0, sx1, sy1 = safe_box(w, h, share)
    x0, y0, x1, y1 = box
    over = {"left": sx0 - x0, "top": sy0 - y0, "right": x1 - sx1, "bottom": y1 - sy1}
    return {k: round(v) for k, v in over.items() if v > 0.5}


class Transitions:
    """Per-cell transition tracker. A cell registers a transition when its value moves
    against its last extreme by at least `delta`, with the darker side below `dark_max`
    (if given). A ramp over several frames still counts once."""

    def __init__(self, n, delta, dark_max=None):
        self.delta, self.dark = delta, (float("inf") if dark_max is None else dark_max)
        self.lo = self.hi = None
        self.dir = [0] * n       # +1 last moved up, -1 last moved down, 0 not yet
        self.times = [[] for _ in range(n)]   # frames on which each cell made a transition
        self.frame = -1

    def step(self, vals):
        """Feed one frame. Returns (cells that went up, cells that went down) on this frame."""
        self.frame += 1
        if self.lo is None:
            self.lo, self.hi = list(vals), list(vals)
            return 0, 0
        up = down = 0
        lo, hi, d, delta, dark, times, f = self.lo, self.hi, self.dir, self.delta, self.dark, self.times, self.frame
        for i, v in enumerate(vals):
            if v < lo[i]:
                lo[i] = v
            if v > hi[i]:
                hi[i] = v
            if d[i] >= 0 and hi[i] - v >= delta and v < dark:
                down += 1
                d[i], lo[i] = -1, v
                times[i].append(f)
            elif d[i] <= 0 and v - lo[i] >= delta and lo[i] < dark:
                up += 1
                d[i], hi[i] = 1, v
                times[i].append(f)
        return up, down


def area_flashes(times, cells, win, area=FLASH_AREA):
    """Most flashes in any window of `win` frames that more than `area` of the screen makes.
    times: per cell, the frames of its transitions (each cell's transitions alternate up and
    down, so flashes = transitions / 2). Counting per cell catches flashing in opposite phase
    and staggered strobes, which a whole-frame average misses. Returns (flashes, start frame)."""
    k = int(area * cells)                    # more than `area`: at least k + 1 cells
    active = [ts for ts in times if len(ts) >= 2]
    if len(active) <= k:
        return 0.0, None
    best, at = 0, None
    for st in sorted({t for ts in active for t in ts}):
        counts = sorted((bisect.bisect_left(ts, st + win) - bisect.bisect_left(ts, st) for ts in active),
                        reverse=True)
        if counts[k] > best:
            best, at = counts[k], st
    return best / 2, at


def read_time(blocks, fps):
    """blocks: [{"name", "words", "in", "out"}]. For each block, the most words on screen
    at once during its life (everything visible counts, not only this block), the hold it
    needs and the hold it gets."""
    out = []
    for b in blocks:
        peak = 0
        for f in range(b["in"], b["out"]):
            peak = max(peak, sum(o["words"] for o in blocks if o["in"] <= f < o["out"]))
        need = max(READ_FLOOR_S, peak * 60.0 / READ_WPM)
        hold = (b["out"] - b["in"]) / fps
        out.append({"name": b["name"], "words_on_screen": peak, "hold_s": round(hold, 2),
                    "need_s": round(need, 2), "ok": hold + 1e-9 >= need})
    return out


def stripe_pairs(line, delta=FLASH_DELTA, dark_max=FLASH_DARK_MAX, tol=0.35):
    """Longest run of regular light-dark stripes along one line of luminance values
    (cd/m2). Stripes are split at the line's mean; a run keeps going while each stripe's
    width stays within `tol` of the run's average and the run has enough contrast (light
    minus dark at least `delta`, dark below `dark_max`). Returns (pairs, start, end)."""
    n = len(line)
    if n < 4:
        return 0, 0, 0
    mean = sum(line) / n
    edges = [i for i in range(1, n) if (line[i] > mean) != (line[i - 1] > mean)]
    best = (0, 0, 0)
    s = 0                                   # run starts at edges[s]
    for k in range(s + 1, len(edges)):
        widths = [edges[j + 1] - edges[j] for j in range(s, k)]
        avg = sum(widths) / len(widths)
        if any(abs(w - avg) > max(1.0, tol * avg) for w in widths):
            s = k - 1
            continue
        seg = line[edges[s]:edges[k]]
        if max(seg) - min(seg) < delta or min(seg) >= dark_max:
            continue
        pairs = (k - s) // 2
        if pairs > best[0]:
            best = (pairs, edges[s], edges[k])
    return best


# ---- ffmpeg I/O ------------------------------------------------------------------------
class DecodeError(Exception):
    pass


ALPHA_FMTS = ("rgba", "argb", "bgra", "abgr", "yuva", "gbrap", "ya8", "ya16", "rgba64", "bgra64")


_EXR_TRC = []


def exr_trc_supported():
    """True when this ffmpeg's EXR decoder still has the apply_trc option (newer builds dropped it)."""
    if not _EXR_TRC and os.environ.get("BCHECK_NO_APPLY_TRC"):  # tests: force the lookup-table path
        _EXR_TRC.append(False)
    if not _EXR_TRC:
        try:
            p = subprocess.run(["ffmpeg", "-hide_banner", "-h", "decoder=exr"], capture_output=True, text=True, timeout=30)
            _EXR_TRC.append("apply_trc" in (p.stdout + p.stderr))
        except (OSError, subprocess.TimeoutExpired):
            _EXR_TRC.append(False)
    return _EXR_TRC[0]


def trc_args(path):
    """Scene-linear EXR has no display curve; encode it with the sRGB curve on decode. On an ffmpeg
    without apply_trc, main() has already converted EXR to display-encoded PNG (exr_to_display)."""
    if not path.lower().endswith(".exr") or not exr_trc_supported():
        return []
    return ["-apply_trc", "iec61966_2_1"]


def is_exr_input(path):
    """True for an .exr file, or a folder whose most common frame extension is .exr."""
    if os.path.isdir(path):
        exts = [os.path.splitext(f)[1].lower() for f in os.listdir(path) if not f.startswith(".") and os.path.splitext(f)[1]]
        return bool(exts) and max(set(exts), key=exts.count) == ".exr"
    return path.lower().endswith(".exr")


def srgb_cube(path, n=4096):
    """Write a 1D LUT (.cube) holding the sRGB encode curve (IEC 61966-2-1) for linear 0-1 input."""
    with open(path, "w") as f:
        f.write(f"LUT_1D_SIZE {n}\nLUT_1D_INPUT_RANGE 0.0 1.0\n")
        for i in range(n):
            x = i / (n - 1)
            y = x * 12.92 if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
            f.write(f"{y:.7f} {y:.7f} {y:.7f}\n")


def exr_to_display(inp, work):
    """Newer ffmpeg builds dropped the EXR decoder's apply_trc option. Encode linear EXR with the same
    sRGB curve through a lookup table (lut1d), into 16-bit PNG under `work`; returns the new path.
    On ffmpeg 8.1.2 the table and apply_trc give identical 8-bit values (live test, 2026-12-13)."""
    cube = os.path.join(work, "srgb.cube")
    if not os.path.exists(cube):
        srgb_cube(cube)
    if os.path.isdir(inp):
        files = sorted(f for f in os.listdir(inp) if f.lower().endswith(".exr") and not f.startswith("."))
        first, src = os.path.join(inp, files[0]), ["-pattern_type", "glob", "-i", os.path.join(glob.escape(inp), "*" + os.path.splitext(files[0])[1])]
        out_dir = os.path.join(work, "frames")
        os.makedirs(out_dir, exist_ok=True)
        out = os.path.join(out_dir, "f%06d.png")
    else:
        first, src = inp, ["-i", inp]
        out = os.path.join(work, "plate.png")
    pq = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=pix_fmt",
                         "-of", "csv=p=0", first], capture_output=True, text=True)
    fmt = "rgba64be" if any(pq.stdout.strip().startswith(f) for f in ALPHA_FMTS) else "rgb48be"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *src, "-vf", f"lut1d=file='{cube}':interp=linear",
                        "-pix_fmt", fmt, *([] if os.path.isdir(inp) else ["-frames:v", "1"]), out],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"bad input: couldn't encode EXR for display ({(r.stderr.strip().splitlines() or ['no message'])[-1][:200]})")
    return out_dir if os.path.isdir(inp) else out


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", *trc_args(path), "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate,field_order,pix_fmt", "-of", "json", path],
                       capture_output=True, text=True)
    if p.returncode:
        why = (p.stderr or "").strip().splitlines()[-1:] or ["no message"]
        raise SystemExit(f"bad input: ffprobe can't read {path} ({why[0][:200]})")
    st = json.loads(p.stdout)["streams"][0]
    num, den = (st.get("r_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    return st["width"], st["height"], fps, st.get("field_order", "unknown"), st.get("pix_fmt", "")


def source_args(inp, fps):
    """ffmpeg input args and the first file. A folder reads every file with its most common
    extension, in name order (glob characters in the path are escaped)."""
    if os.path.isdir(inp):
        files = sorted(f for f in os.listdir(inp) if not f.startswith(".") and os.path.splitext(f)[1])
        if not files:
            raise SystemExit(f"bad input: {inp} has no frames")
        exts = [os.path.splitext(f)[1] for f in files]
        ext = max(set(exts), key=exts.count)
        first = next(f for f in files if f.endswith(ext))
        return (["-framerate", str(fps or 30), *trc_args(first), "-pattern_type", "glob", "-i",
                 os.path.join(glob.escape(inp), "*" + ext)], os.path.join(inp, first))
    return [*trc_args(inp), "-i", inp], inp


# No frame for this long and ffmpeg is stopped (an unreadable --plate once ran for 14 h). Generous on
# purpose: long renders need long timeouts. BCHECK_STALL_S overrides it, tests set it low.
STALL_S = float(os.environ.get("BCHECK_STALL_S") or 600)


def clip_seconds(inp, fps):
    """Length of the input in seconds, or None when it can't be told (then the plate input gets no -t)."""
    if os.path.isdir(inp):
        n = sum(1 for f in os.listdir(inp) if not f.startswith(".") and os.path.splitext(f)[1])
        return n / fps if fps else None
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", inp],
                           capture_output=True, text=True, timeout=120)
        return float(p.stdout.strip())
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return None


def frames(src, size, fmt="rgb24", extra=None, graph=None):
    """Yield raw frames from ffmpeg at `size`. `extra` adds inputs; `graph` replaces the
    scale filter with a filter_complex whose output is labelled [out]."""
    w, h = size
    ch = {"rgb24": 3, "rgba": 4, "gray": 1}[fmt]
    cmd = ["ffmpeg", "-v", "error", "-xerror", *src, *(extra or [])]
    cmd += (["-filter_complex", graph, "-map", "[out]"] if graph
            else ["-vf", f"scale={w}:{h}:flags=area"])
    cmd += ["-f", "rawvideo", "-pix_fmt", fmt, "pipe:1"]
    # stderr goes to a file: a pipe read only at the end deadlocks once ffmpeg writes ~64 KB.
    # -xerror stops on the first decode error, so a corrupt frame fails instead of being dropped.
    with tempfile.TemporaryFile() as errf:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errf)
        n = w * h * ch
        last, done, stalled = [time.monotonic()], threading.Event(), []

        def watch():
            while not done.wait(min(5.0, STALL_S / 4)):
                if time.monotonic() - last[0] > STALL_S:
                    stalled.append(True)
                    p.kill()
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            while True:
                buf = p.stdout.read(n)
                if len(buf) < n:
                    break
                last[0] = time.monotonic()
                yield buf
        finally:
            done.set()
            p.stdout.close()
            try:
                p.wait(timeout=60)
            except subprocess.TimeoutExpired:   # stopped early and ffmpeg didn't exit: never leave it running
                p.kill()
                p.wait()
        if stalled:
            raise DecodeError(f"ffmpeg gave no frame for {STALL_S:g} s and was stopped")
        if p.returncode:
            errf.seek(0)
            tail = errf.read().decode(errors="replace").strip().splitlines()
            raise DecodeError((tail[-1] if tail else f"ffmpeg exit {p.returncode}")[:160])


def mask_bbox(gray, w, h, thresh):
    """Bounding box (x0, y0, x1, y1) of bytes above `thresh` in a w x h gray buffer, or None."""
    m = gray.translate(bytes(1 if i > thresh else 0 for i in range(256)))
    x0, x1, y0, y1 = w, -1, None, None
    for y in range(h):
        row = m[y * w:(y + 1) * w]
        i = row.find(1)
        if i < 0:
            continue
        x0, x1 = min(x0, i), max(x1, row.rfind(1))
        if y0 is None:
            y0 = y
        y1 = y
    return None if y0 is None else (x0, y0, x1 + 1, y1 + 1)


# ---- checks --------------------------------------------------------------------------
def check_flash(src, fps):
    gw, gh = FLASH_GRID
    cells = gw * gh
    lum = Transitions(cells, FLASH_DELTA, FLASH_DARK_MAX)
    red = Transitions(cells, RED_DELTA)
    n = 0
    for buf in frames(src, FLASH_GRID):
        n += 1
        L, Rv = [], []
        for i in range(0, len(buf), 3):
            r, g, b = buf[i], buf[i + 1], buf[i + 2]
            L.append(nits(r, g, b))
            Rv.append(red_value(r, g, b)[0])
        lum.step(L)
        red.step(Rv)
    win = max(1, round(fps))
    return n, area_flashes(lum.times, cells, win), area_flashes(red.times, cells, win)


def check_safe(src, w, h, plate=None, alpha=False, seconds=None):
    """Content box per frame against action safe. Content is alpha above ALPHA_MIN, or any
    channel more than CONTENT_DELTA from the plate (ffmpeg computes the difference)."""
    gw, gh = SAFE_GRID
    sx, sy = w / gw, h / gh
    sc = f"scale={gw}:{gh}:flags=area"
    if alpha:
        graph, extra, thresh = f"[0:v]format=rgba,alphaextract,{sc}[out]", None, ALPHA_MIN
    else:
        t = f"'if(gt(val,{CONTENT_DELTA}),255,0)'"
        # -t ends the looped plate with the clip, so a plate that stops decoding can't keep ffmpeg alive.
        extra = ["-loop", "1", *(["-t", f"{seconds + 1:.3f}"] if seconds else []), *trc_args(plate), "-i", plate]
        graph = (f"[0:v]{sc},format=gbrp[a];[1:v]{sc},format=gbrp[b];"
                 f"[a][b]blend=all_mode=difference:shortest=1,format=rgb24,"
                 f"lutrgb=r={t}:g={t}:b={t},format=gray[out]")
        thresh = 0
    worst, union, frames_over = {}, None, []
    for k, buf in enumerate(frames(src, SAFE_GRID, "gray", extra, graph)):
        bb = mask_bbox(buf, gw, gh, thresh)
        if bb is None:
            continue
        box = (bb[0] * sx, bb[1] * sy, bb[2] * sx, bb[3] * sy)
        union = box if union is None else (min(union[0], box[0]), min(union[1], box[1]),
                                           max(union[2], box[2]), max(union[3], box[3]))
        over = box_vs_safe(box, w, h, ACTION_SAFE)
        if over:
            frames_over.append(k)
            for e, v in over.items():
                worst[e] = max(worst.get(e, 0), v)
    return union, worst, frames_over


FLOW_SHIFT = 8      # px at the pattern grid: the largest per-frame scroll checked
STILL_NITS = 2.0    # mean change below this counts as no change


def motion_kind(L0, L1, w, h, stride=7, max_shift=FLOW_SHIFT):
    """'still', 'flow' (everything that changed is explained by one steady shift, such as a
    scroll or crawl) or 'moving' (flashing, reversing or oscillating). A stripe that reverses
    phase looks the same as one shifted by half its period, so callers pass max_shift below
    half the stripe period: only shifts that can't be a reversal count as flow."""
    idx = [i for i in range(0, w * h, stride)]
    base = [abs(L1[i] - L0[i]) for i in idx]
    if sum(base) / len(base) <= STILL_NITS:
        return "still"
    for dx, dy in [(d, 0) for d in range(-max_shift, max_shift + 1) if d] + \
                  [(0, d) for d in range(-max_shift, max_shift + 1) if d]:
        tot = 0.0
        for j, i in enumerate(idx):
            x, y = i % w - dx, i // w - dy
            if 0 <= x < w and 0 <= y < h:
                tot += min(base[j], abs(L1[i] - L0[y * w + x]))
        if tot / len(idx) <= STILL_NITS:
            return "flow"
    return "moving"


def stripe_area(L, gw, gh):
    rows = [L[y * gw:(y + 1) * gw] for y in range(gh)]
    cols = [[L[y * gw + x] for y in range(gh)] for x in range(gw)]
    """Share of the screen covered by stripe runs, and the shortest stripe period (px)."""
    area, period = 0.0, float("inf")
    for lines, length, other in ((rows, gw, gh), (cols, gh, gw)):
        covered = 0.0
        for line in lines:
            p, a, b = stripe_pairs(line)
            if p > PATTERN_PAIRS:
                covered += (b - a) / length
                period = min(period, (b - a) / p)
        area = max(area, covered / other)
    return area, period


def check_pattern(src, every):
    """Sample every `every` frames (at least 2). A sample with a stripe field over 25% is
    judged with the next frame: moving fields fail over 25%, still or smoothly flowing ones
    over 40% (BT.1702-3 exempts smooth one-way flow; this keeps the still limit for it)."""
    gw, gh = PATTERN_GRID
    every = max(2, every)
    hits, flow, pending = [], [], None
    lum = lambda buf: [nits(buf[i], buf[i + 1], buf[i + 2]) for i in range(0, len(buf), 3)]
    for k, buf in enumerate(frames(src, PATTERN_GRID)):
        if pending is not None:
            kind = motion_kind(pending[1], lum(buf), gw, gh,
                               max_shift=min(FLOW_SHIFT, math.ceil(pending[3] / 2) - 1))
            limit = PATTERN_AREA_MOVING if kind == "moving" else PATTERN_AREA_STILL
            if kind == "flow":
                flow.append(pending[0])
            if pending[2] >= limit:
                hits.append((pending[0], round(pending[2], 2), kind))
            pending = None
        if k % every:
            continue
        L = lum(buf)
        area, period = stripe_area(L, gw, gh)
        if area >= PATTERN_AREA_MOVING:
            pending = (k, L, area, period)
    if pending is not None and pending[2] >= PATTERN_AREA_STILL:      # last frame: no next frame
        hits.append((pending[0], round(pending[2], 2), "still"))
    return hits, flow


# ---- motion: thin-line shimmer and scroll speed (sources: references/broadcast-thresholds.md) ----
ROW_STEP = 8          # sample every 8th row at full width, so thin lines keep full horizontal resolution
LINE_PROM = 40        # 8-bit: a thin line stands this far above the pixels 4 px either side
LINE_REACH = 3        # ... and is back under half that height 3 px out (about 5 px wide or thinner)
TRACK_PX = 2          # follow each line this far from frame to frame
SHIMMER_PULSE = 0.05  # judgement: a line whose peak brightness swings over 5% reads as shimmer at speed
SHIMMER_SWINGS = 2.0  # ... and swings back and forth at least this often a second (a one-off glint doesn't)
SHIMMER_LINES = 5     # fail when at least this many lines shimmer
SCROLL_TRAVEL = 20    # px: a line that travels further than this is scrolling content, not a held line
SPEED_MIN = 0.25      # px per frame: slower rows are not reported as scrolling
SCROLL_ENERGY = 4     # mean 8-bit change a row needs between frames before its speed is measured
SPEED_TOL = 0.05      # px per frame from a whole number still counts as whole-pixel


def thin_peaks(row):
    """Columns where a thin bright line crosses this row."""
    out = []
    for x in range(4, len(row) - 4):
        v = row[x]
        if v < row[x - 1] or v <= row[x + 1]:
            continue
        floor = min(row[x - 4], row[x + 4])
        prom = v - floor
        if prom >= LINE_PROM and row[x - LINE_REACH] < v - prom / 2 and row[x + LINE_REACH] < v - prom / 2:
            out.append(x)
    return out


def row_shift(a, b, max_shift=8, stride=1):
    """Sub-pixel horizontal shift of row b against row a (positive = moved right), or None."""
    n = len(a)
    sad = {}
    for s in range(-max_shift, max_shift + 1):
        lo, hi = max(0, -s) + max_shift, min(n, n - s) - max_shift
        sad[s] = sum(abs(b[x + s] - a[x]) for x in range(lo, hi, stride)) / max(1, (hi - lo) // stride)
    best = min(sad, key=sad.get)
    if abs(best) == max_shift:
        return None
    l, c, r = sad[best - 1], sad[best], sad[best + 1]
    d = max(l, r) - c                  # SAD is V-shaped near its minimum: fit two lines, not a parabola
    return best + (0.5 * (l - r) / d if d > 0 else 0.0)


def check_motion(src, w, h, start):
    """Thin-line shimmer and steady horizontal scroll speed, from frame `start` on (the settled part)."""
    gh = max(1, h // ROW_STEP)
    rows_y = [round((i + 0.5) * h / gh) for i in range(gh)]
    lines, series, prev, pairs = None, None, None, {}
    for k, buf in enumerate(frames(src, (w, gh), "gray", graph=f"[0:v]scale={w}:{gh}:flags=neighbor,format=gray[out]")):
        if k < start:
            continue
        rows = [buf[i * w:(i + 1) * w] for i in range(gh)]
        if lines is None:
            lines = [[r, x] for r in range(gh) for x in thin_peaks(rows[r])]
            starts = [x for _r, x in lines]
            series = [[] for _ in lines]
        for i, ln in enumerate(lines):
            if ln is None:
                continue
            r, x = ln
            lo, hi = max(0, x - TRACK_PX), min(w, x + TRACK_PX + 1)
            seg = rows[r][lo:hi]
            v = max(seg)
            ln[1] = lo + seg.index(v)
            series[i].append(v)
        if prev is not None and (k - start) % 5 == 0:   # speed: a frame pair every 5 frames is enough
            for r in range(gh):
                a, b = prev[r], rows[r]
                if a == b or sum(abs(p - q) for p, q in zip(a, b)) / w < SCROLL_ENERGY:   # every pixel: a stride aliases with stroke spacing
                    continue
                s = row_shift(a, b)
                if s is not None:
                    pairs.setdefault(r, []).append(s)
        prev = rows
    n = len(series[0]) if series else 0
    shimmer = []
    for (r, x), x_start, s in zip(lines or [], starts if lines else [], series or []):
        if len(s) < 10 or max(s) < LINE_PROM:
            continue
        if abs(x - x_start) > SCROLL_TRAVEL:   # scrolling type, not a held line: the speed readout covers it
            continue
        top = max(s)
        if min(s) < top / 2:          # the line left this row or faded out: not a pulse on a held line
            continue
        pulse = (top - min(s)) / top
        swings, d0 = 0, 0
        for a, b in zip(s, s[1:]):
            d = b - a
            if abs(d) >= top * SHIMMER_PULSE / 4:
                if d0 and (d > 0) != (d0 > 0):
                    swings += 1
                d0 = d
        shimmer.append((rows_y[r], pulse, swings))
    speeds = []
    for r, v in sorted(pairs.items()):
        if len(v) < 4:
            continue
        v.sort()
        med = v[len(v) // 2]
        if abs(med) >= SPEED_MIN and v[-len(v) // 4 - 1] - v[len(v) // 4] < 0.1:
            speeds.append((rows_y[r], med))
    return shimmer, speeds, n


def speed_bands(speeds, h):
    """Group neighbouring rows that scroll at one speed: [(y0, y1, px_per_frame)]."""
    bands = []
    for y, s in speeds:
        if bands and y - bands[-1][1] <= 2 * h / max(1, h // ROW_STEP) and abs(s - bands[-1][2]) < 0.05:
            bands[-1][1] = y
        else:
            bands.append([y, y, s, 0])
        bands[-1][3] += 1
    return [tuple(b[:3]) for b in bands if b[3] >= 2]   # one sampled row alone is too often a band's edge


# ---- auto content boxes (no plate, no alpha, no text boxes) ------------------------------
AUTO_WHITE = 200      # 8-bit: every channel at or above this counts as type (type is usually white)
AUTO_ROW_MIN = 20     # white pixels a row needs to count (dust and specks don't)
AUTO_GAP = 6          # rows: a gap this small still belongs to the same text band


def last_frame(inp, src, w, h):
    if os.path.isdir(inp):
        files = sorted(f for f in os.listdir(inp) if not f.startswith("."))
        ext = os.path.splitext(src[-1])[1]
        path = os.path.join(inp, [f for f in files if f.endswith(ext)][-1])
        s = [*trc_args(path), "-i", path]
    else:
        s = ["-sseof", "-1", *src]
    last = None
    for buf in frames(s, (w, h), "rgb24"):
        last = buf
    return last


def auto_bands(rgb, w, h):
    """Near-white text bands on one frame: [(x0, y0, x1, y1, crawl)], boxes exclusive at x1, y1."""
    rows = []
    for y in range(h):
        row = rgb[y * w * 3:(y + 1) * w * 3]
        cols = [x for x in range(w) if row[3 * x] >= AUTO_WHITE and row[3 * x + 1] >= AUTO_WHITE and row[3 * x + 2] >= AUTO_WHITE]
        rows.append(cols if len(cols) >= AUTO_ROW_MIN else None)
    bands, cur = [], None
    for y, cols in enumerate(rows):
        if cols:
            if cur and y - cur[3] <= AUTO_GAP:
                cur[0], cur[2], cur[3] = min(cur[0], cols[0]), max(cur[2], cols[-1]), y
            else:
                cur = [cols[0], y, cols[-1], y]
                bands.append(cur)
    out = []
    for x0, y0, x1, y1 in bands:
        crawl = x1 - x0 >= 0.9 * w     # spans the frame: a crawl (word gaps can leave either edge empty)
        out.append((x0, y0, x1 + 1, y1 + 1, crawl))
    return out


def ranges(frames_list):
    out, s = [], None
    for i, f in enumerate(frames_list):
        if s is None:
            s = f
        if i + 1 == len(frames_list) or frames_list[i + 1] != f + 1:
            out.append(f"{s}" if s == f else f"{s}-{f}")
            s = None
    return ", ".join(out[:6]) + (" ..." if len(out) > 6 else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input")
    ap.add_argument("--fps", type=float)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--plate")
    g.add_argument("--alpha", action="store_true")
    ap.add_argument("--text")
    ap.add_argument("--json")
    ap.add_argument("--pattern-every", type=int, default=0,
                    help="check every Nth frame for patterns (default: 2 per second)")
    a = ap.parse_args(argv)

    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        print("bad input: needs ffmpeg and ffprobe on PATH", file=sys.stderr)
        return 2
    if not os.path.exists(a.input):
        print(f"bad input: {a.input} not found", file=sys.stderr)
        return 2
    exr_note = None
    if not exr_trc_supported() and (is_exr_input(a.input) or (a.plate and os.path.isfile(a.plate) and is_exr_input(a.plate))):
        work = tempfile.mkdtemp(prefix="bcheck-exr-")
        atexit.register(shutil.rmtree, work, True)
        if is_exr_input(a.input):
            a.input = exr_to_display(a.input, work)
        if a.plate and os.path.isfile(a.plate) and is_exr_input(a.plate):
            a.plate = exr_to_display(a.plate, work)
        exr_note = "EXR: encoded with the sRGB curve through a lookup table (this ffmpeg's EXR decoder has no apply_trc)"
    src, first = source_args(a.input, a.fps)
    w, h, pfps, scan, pix = probe(first)
    if a.alpha and not any(pix.startswith(f) for f in ALPHA_FMTS):
        print(f"bad input: --alpha needs frames with an alpha channel (got {pix or 'unknown'})", file=sys.stderr)
        return 2
    fps = a.fps or (pfps if not os.path.isdir(a.input) else 0)
    if not fps:
        print("bad input: a folder of frames needs --fps", file=sys.stderr)
        return 2
    if os.path.isdir(a.input):
        src[1] = str(fps)

    res, fail = {}, False
    lines = [f"Format: {w}x{h}, {fps:.3f} fps, scan {scan} (measured)"]
    if exr_note:
        lines.append(exr_note)

    # safe areas
    blocks = None
    if a.text:
        try:
            blocks = json.load(open(a.text))
            for b in blocks:
                b.setdefault("words", len(str(b.get("text", "")).split()))
                if "in" not in b or "out" not in b or b["out"] <= b["in"]:
                    raise ValueError(f"block {b.get('name')} needs in < out")
        except (OSError, ValueError, TypeError) as e:
            print(f"bad input: --text: {e}", file=sys.stderr)
            return 2
    title = []
    for b in blocks or []:
        if "box" in b:
            x, y, bw, bh = b["box"]
            over = box_vs_safe((x, y, x + bw, y + bh), w, h, TITLE_SAFE)
            if over:
                title.append(f"{b['name']} past title safe by " + ", ".join(f"{k} {v} px" for k, v in over.items()))
    plate = a.plate
    if plate and not os.path.isfile(plate):
        print(f"bad input: plate {plate} not found", file=sys.stderr)
        return 2
    if plate and subprocess.run(["ffmpeg", "-v", "error", *trc_args(plate), "-i", plate, "-frames:v", "1",
                                 "-f", "null", "-"], capture_output=True).returncode:
        print(f"bad input: ffmpeg can't decode plate {plate}", file=sys.stderr)
        return 2
    safe_err = None
    if a.plate or a.alpha:
        try:
            union, worst, over_frames = check_safe(src, w, h, plate, a.alpha,
                                                   clip_seconds(a.input, fps) if plate else None)
        except DecodeError as e:
            safe_err, union, worst, over_frames = str(e), None, {}, []
        res["safe"] = {"content_box": union and [round(v) for v in union], "action_over": worst,
                       "frames_over": over_frames, "title_over": title}
        if safe_err:
            if title:
                fail = True
            lines.append(("Safe areas: fail " + "; ".join(title) + "; " if title else "Safe areas: not run ")
                         + f"(action safe: decode failed: {safe_err})")
        elif worst or title:
            fail = True
            parts = []
            if worst:
                parts.append("content past action safe (93%) by " + ", ".join(f"{k} {v} px" for k, v in worst.items())
                             + f" on frames {ranges(over_frames)}; full-bleed wipes may be fine, essential info is not")
            parts += title
            lines.append("Safe areas: fail " + "; ".join(parts))
        elif union is None:
            lines.append("Safe areas: not run (no content found against the plate or alpha; check them)")
        else:
            lines.append(f"Safe areas: pass content box {[round(v) for v in union]} inside action safe 93%")
            if title == [] and blocks and any("box" in b for b in blocks):
                lines[-1] += "; text inside title safe 90%"
    elif title:
        fail = True
        lines.append("Safe areas: fail " + "; ".join(title) + " (action safe not run: give --plate or --alpha)")
    elif blocks and any("box" in b for b in blocks):
        lines.append("Safe areas: pass text inside title safe 90% (action safe not run: give --plate or --alpha)")
    else:
        try:
            rgb = last_frame(a.input, src, w, h)
        except DecodeError:
            rgb = None
        bands = auto_bands(rgb, w, h) if rgb else []
        res["safe"] = {"auto_bands": [list(b) for b in bands]}
        if not bands:
            lines.append("Safe areas: not run (no near-white type found on the last frame; give --plate or --alpha, and text boxes with --text)")
        else:
            sx0, sy0, sx1, sy1 = safe_box(w, h, TITLE_SAFE)
            bad, notes = [], []
            for x0, y0, x1, y1, crawl in bands:
                over = box_vs_safe((sx0 + 1 if crawl else x0, y0, sx1 - 1 if crawl else x1, y1), w, h, TITLE_SAFE)
                if over:
                    bad.append(f"rows {y0}-{y1 - 1} past title safe by " + ", ".join(f"{k} {v} px" for k, v in over.items()))
                if crawl:
                    notes.append(f"crawl at rows {y0}-{y1 - 1} spans the frame, so only its top and bottom are checked")
            low = max(bands, key=lambda b: b[3])
            tail = (f"; lowest text ends at row {low[3] - 1}, {round(sy1 - low[3])} px clear of the title-safe edge at {round(sy1)}"
                    + ("; " + "; ".join(notes) if notes else "")
                    + " (auto: near-white type on the last frame; coloured type and action safe need --text, --plate or --alpha)")
            if bad:
                fail = True
                lines.append("Safe areas: fail " + "; ".join(bad) + tail)
            else:
                lines.append(f"Safe areas: pass {len(bands)} text band(s) inside title safe 90%" + tail)

    # read time
    if blocks:
        rt = read_time(blocks, fps)
        res["read_time"] = rt
        short = [r for r in rt if not r["ok"]]
        if short:
            fail = True
            lines.append("Read time: fail " + "; ".join(f"{r['name']} {r['words_on_screen']} words on screen, held {r['hold_s']} s, needs {r['need_s']} s" for r in short))
        else:
            lines.append(f"Read time: pass {len(rt)} block(s) held long enough at {READ_WPM:g} words/min, floor {READ_FLOOR_S:g} s")
    else:
        lines.append("Read time: not run (give text blocks with --text)")

    # flash and red flash
    try:
        n, (fl, fl_at), (rf, rf_at) = check_flash(src, fps)
    except DecodeError as e:
        print(f"bad input: decode failed: {e}", file=sys.stderr)
        return 2
    res["flash"] = {"frames": n, "max_flashes_1s": fl, "at_frame": fl_at,
                    "max_red_flashes_1s": rf, "red_at_frame": rf_at}
    if n == 0:
        print("bad input: no frames decoded", file=sys.stderr)
        return 2
    every = max(2, a.pattern_every or round(fps / 2))
    try:
        (hits, flow), pat_err = check_pattern(src, every), None
    except DecodeError as e:
        hits, flow, pat_err = [], [], str(e)
    win = max(1, round(fps))
    for label, v, at in (("Flash", fl, fl_at), ("Red flash", rf, rf_at)):
        if v > FLASH_MAX_PER_S:
            fail = True
            lines.append(f"{label}: fail {v:g} flashes in 1 s from frame {at} over {FLASH_AREA:.0%}+ of the screen (limit {FLASH_MAX_PER_S})")
            if any(at - every <= k < at + win for k in flow):
                lines[-1] += "; a smoothly scrolling stripe field is on screen then, so this may be the scroll: confirm with a certified PSE tool before re-animating"
        else:
            lines.append(f"{label}: pass most in any 1 s: {v:g} (limit {FLASH_MAX_PER_S}, area {FLASH_AREA:.0%})")
    lines[-1] += " (red rule from a W3C draft; BT.1702 has none)"

    # pattern
    res["pattern"] = {"every": every, "hits": hits, "flow_frames": flow, "error": pat_err}
    if pat_err:
        lines.append(f"Pattern: not run (decode failed: {pat_err})")
    elif hits:
        fail = True
        lines.append(f"Pattern: fail more than {PATTERN_PAIRS} regular light-dark pairs on frames "
                     + ", ".join(f"{k} ({ar:.0%}, {kind})" for k, ar, kind in hits[:8])
                     + (" ..." if len(hits) > 8 else "")
                     + f" (limits {PATTERN_AREA_MOVING:.0%} moving, {PATTERN_AREA_STILL:.0%} still or smooth one-way flow)")
    else:
        lines.append(f"Pattern: pass no regular stripe field over the limits (horizontal and vertical only; every {every} frames)")
    # motion: thin-line shimmer and scroll speed, on the second half (the settled part)
    try:
        shim, speeds, mn = check_motion(src, w, h, n // 2)
        mot_err = None
    except DecodeError as e:
        shim, speeds, mn, mot_err = [], [], 0, str(e)
    secs = mn / fps if mn else 0
    pulsing = [(y, p, sw) for y, p, sw in shim if p > SHIMMER_PULSE and secs and sw / secs >= SHIMMER_SWINGS]
    bands = speed_bands(speeds, h)
    res["motion"] = {"from_frame": n // 2, "lines_tracked": len(shim),
                     "shimmer": [{"y": y, "pulse": round(p, 3), "swings_per_s": round(sw / secs, 1)} for y, p, sw in pulsing],
                     "scroll": [{"rows": [y0, y1], "px_per_frame": round(s, 3), "px_per_s": round(s * fps, 2)} for y0, y1, s in bands],
                     "error": mot_err}
    if mot_err:
        lines.append(f"Thin-line shimmer: not run (decode failed: {mot_err})")
    elif len(pulsing) >= SHIMMER_LINES:
        fail = True
        med = sorted(p for _, p, _ in pulsing)[len(pulsing) // 2]
        lines.append(f"Thin-line shimmer: fail {len(pulsing)} of {len(shim)} thin lines pulse in brightness "
                     f"(median {med:.0%}, over {SHIMMER_PULSE:.0%}, back and forth {SHIMMER_SWINGS:g}+ times a second) "
                     f"from frame {n // 2}; usually a slow move of fine lines by less than a pixel a frame: stop the move, "
                     f"move a whole number of pixels a frame, or soften the lines")
    else:
        lines.append(f"Thin-line shimmer: pass {len(pulsing)} of {len(shim)} thin lines pulse (fail at {SHIMMER_LINES}+, "
                     f"over {SHIMMER_PULSE:.0%}) from frame {n // 2}")
    if not mot_err:
        if bands:
            parts = []
            for y0, y1, s in bands:
                frac = abs(s - round(s)) > SPEED_TOL
                near = sorted({max(1, math.floor(abs(s))), max(1, math.ceil(abs(s)))})
                parts.append(f"rows {y0}-{y1} {abs(s):.2f} px/frame {'left' if s < 0 else 'right'} ({abs(s) * fps:.1f} px/s), "
                             + ("fractional: thin strokes flicker or step; nearest whole-pixel speed "
                                + " or ".join(f"{p} px/frame ({p * fps:.2f} px/s)" for p in near) if frac else "whole-pixel"))
            lines.append("Scroll speed: " + "; ".join(parts) + " (horizontal only; advice, not a fail)")
        else:
            lines.append("Scroll speed: no steady horizontal scroll found")
    lines.append("Audio sync to settle: not run (the script has no audio check; compare hits with settle frames)")

    print("Broadcast pass")
    for l in lines:
        print("  " + l)
    print("Screening only: not a certified PSE test.")
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"lines": lines, "results": res}, f, indent=2)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
