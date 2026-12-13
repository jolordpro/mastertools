"""solo_sum.py: do the one-light renders add up to the full render? (teardown step 5 check)

Plain python3, no Cinema 4D. Reads the .f32 float renders light_solo.py writes (linear render space), so the sum is exact maths,
not a guess from display PNGs.

  python3 solo_sum.py <folder written by light_solo.py> [--tol 0.05]
  python3 solo_sum.py --full all.f32 --none none.f32 solo_a.f32 solo_b.f32 [--tol 0.05]

Predicted = sum(solos) - (N-1) x none (the every-light-off frame holds emission and anything not a light; trap 8).
Pass when the frame mean is within --tol of the full render and the median error on lit pixels is within 3x tol.
Exit 0 pass, 1 fail, 2 bad input. Writes solo_sum.json beside the inputs when given a folder.
"""
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import td_core  # noqa: E402


def listed_solos(folder):
    """Solo names this run rendered, from light_solo.txt ('solo_<nn>_<name> ok=True 12.3s'), or None."""
    txt = os.path.join(folder, "light_solo.txt")
    if not os.path.isfile(txt):
        return None
    with open(txt, encoding="utf-8") as fh:
        names = [ln.split()[0] for ln in fh if ln.startswith("solo_") and " ok=" in ln]
    return names or None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder", nargs="?", help="light_solo.py output folder (solo_*.f32, none.f32, all.f32)")
    ap.add_argument("solos", nargs="*", help="solo .f32 files (when not using a folder)")
    ap.add_argument("--full", help="the all-lights .f32")
    ap.add_argument("--none", help="the every-light-off .f32 (optional but recommended)")
    ap.add_argument("--tol", type=float, default=0.05, help="relative tolerance on the frame mean (default 0.05)")
    a = ap.parse_args(argv)

    out_json = None
    if a.folder and os.path.isdir(a.folder):
        solos = sorted(glob.glob(os.path.join(a.folder, "solo_*.f32")))
        listed = listed_solos(a.folder)
        if listed is not None:                 # use only this run's solos; a reused folder may hold old ones
            stale = [p for p in solos if os.path.basename(p)[:-4] not in listed]
            solos = [os.path.join(a.folder, n + ".f32") for n in listed]
            if stale:
                print("solo_sum: ignoring %d solo file(s) not in light_solo.txt: %s"
                      % (len(stale), ", ".join(os.path.basename(p) for p in stale)))
        full = os.path.join(a.folder, "all.f32")
        none = os.path.join(a.folder, "none.f32")
        none = none if os.path.isfile(none) else None
        out_json = os.path.join(a.folder, "solo_sum.json")
    else:
        solos = ([a.folder] if a.folder else []) + a.solos
        full, none = a.full, a.none
    if not solos or not full or not os.path.isfile(full):
        print("solo_sum: need solo .f32 files and the full render (all.f32)")
        return 2
    try:
        size = None
        data = []
        for p in solos + [full] + ([none] if none else []):
            w, h, v = td_core.read_f32(p)
            if size and (w, h) != size:
                raise ValueError("%s is %dx%d, others are %dx%d" % (p, w, h, size[0], size[1]))
            size = (w, h)
            data.append(v)
        res = td_core.solo_sum_check(data[:len(solos)], data[-1] if none else None, data[len(solos)], a.tol)
    except (OSError, ValueError) as e:
        print("solo_sum: bad input: %s" % e)
        return 2
    res["files"] = {"solos": [os.path.basename(p) for p in solos], "full": os.path.basename(full),
                    "none": os.path.basename(none) if none else None}
    if not none:
        res["warning"] = "no none.f32: emissive materials are counted once per solo (trap 8)"
    print("solo sum: %d solos, frame mean %.5f predicted vs %.5f full, error %.2f%% (tolerance %.1f%%), "
          "median lit-pixel error %s -> %s"
          % (res["solos"], res["mean_pred"], res["mean_full"], res["rel_mean_err"] * 100, a.tol * 100,
             "n/a" if res["median_px_err"] is None else "%.2f%%" % (res["median_px_err"] * 100),
             "PASS" if res["pass"] else "FAIL"))
    for k in ("note", "warning"):
        if k in res:
            print("solo sum %s: %s" % (k, res[k]))
    if out_json:
        with open(out_json, "w") as fh:
            json.dump(res, fh, indent=1)
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
