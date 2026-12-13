"""light_solo.py: one light on at a time, plus every-light-off and all-lights frames (teardown step 5). Draft
renders, 640 only. Never saves. Check the result with solo_sum.py (python3, no C4D).

  c4dpy light_solo.py SCENE=/abs/scene.c4d HERO="Logo" OUT=/abs/teardown/solos
  python3 solo_sum.py /abs/teardown/solos

Arguments (env):
  SCENE, HERO (required; a wrong hero name stops with exit 3 before any render)
  OUT     output folder (required), outside the scene's folder
  VIEW    front (a close camera square to the hero, default) or shot (the scene's own camera)
  LIGHTS  comma list of light names to solo (default: every light that is on in the scene)
  CAMERA, FRAME, SIZE (square, 640 at most; default 640), DROP_POSTS (default "Magic Bullet")
Lights that are off in the scene stay off in every frame. Writes solo_<nn>_<name>.png/.f32, none.*, all.*,
light_solo.txt (with each light's linking mode and list, traps 5 and 6) into OUT. Exit 6 if a render fails.
Denoise is switched off (in memory) so the frames add up; the "none" frame keeps one zero-intensity light on,
because with every light off the renderer adds a default light (trap 20).
"""
import os
import re
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import td_c4d as T  # noqa: E402  (first: exits cleanly outside c4dpy)

import c4d  # noqa: E402


def label(i, o):
    return "%02d_%s" % (i, re.sub(r"[^A-Za-z0-9.-]+", "", T.path(o).replace(" > ", "-"))[-60:])


def linking_line(doc, o):
    mid, lid = getattr(c4d, "REDSHIFT_LIGHT_EXCLUSION_MODE", None), getattr(c4d, "REDSHIFT_LIGHT_EXCLUSION_LIST", None)
    if mid is None or lid is None:
        return "linking: n/a in this build"
    try:
        lst = o[lid]
        names = [lst.ObjectFromIndex(doc, k).GetName() for k in range(lst.GetObjectCount()) if lst.ObjectFromIndex(doc, k)]
        return "linking mode %s list %s" % (o[mid], names)
    except Exception as e:
        return "linking read error: %s" % e


def main():
    view = (T.env("VIEW") or "front").lower()
    if view not in ("front", "shot"):
        T.fail(2, "VIEW must be front or shot")
    size = T.size_arg()
    s = T.setup_probe()                       # wrong HERO exits 3 here, before any render
    doc, out, objs = s["doc"], s["out"], s["objs"]
    lights = [o for o in objs if o.GetType() in T.RS_LIGHT_IDS + (c4d.Olight,)]
    on = [o for o in lights if o[c4d.ID_BASEOBJECT_GENERATOR_FLAG]]
    pick = [n.strip() for n in (T.env("LIGHTS") or "").split(",") if n.strip()]
    solos = [T.find(lights, n, "Light") for n in pick] if pick else on
    off = [T.path(o) for o in solos if o not in on]
    if off:
        T.fail(3, "LIGHTS names lights that are off in the scene (they stay off): %s" % ", ".join(off))
    if not solos:
        T.fail(3, "no lights that are on in this scene")
    log = ["scene %s | hero %s | frame %d | view %s" % (os.path.basename(s["scene"]), T.path(s["hero"]), s["frame"], view)]
    log += T.prep_render(doc, size, size)
    log.append(T.denoise_off(doc))
    for i, o in enumerate(lights):
        log.append("light %s | on=%s | %s" % (label(i, o), bool(o[c4d.ID_BASEOBJECT_GENERATOR_FLAG]), linking_line(doc, o)))
    if view == "front":
        hfov = T.camera_hfov(s["cam"], doc) if s["cam"] else 41.8
        T.view_camera(doc, s["cam"], s["ctr"], s["mg"], 0, 0, T.frame_distance(s["half"], hfov), "front")
    elif s["cam"]:
        doc.GetRenderBaseDraw().SetSceneCamera(s["cam"])
    jobs = [("solo_" + label(lights.index(o), o), [o]) for o in solos] + [("none", []), ("all", on)]
    bad = 0
    for name, lit in jobs:
        for o in lights:
            o[c4d.ID_BASEOBJECT_GENERATOR_FLAG] = o in lit
        zero = None
        try:
            zero = T.zero_light(doc) if not lit else None  # trap 20: no lights on means a default light
            if zero:
                log.append("none: zero-intensity light added (%s)" % zero.GetName())
            ok, secs = T.render_view(doc, os.path.join(out, name + ".png"), frame=s["frame"], fps=s["fps"])
        except Exception:
            ok, secs = False, 0.0
            log.append(traceback.format_exc())
        if zero:
            zero.Remove()
        bad += 0 if ok else 1
        log.append("%s ok=%s %.1fs" % (name, ok, secs))
    if pick and set(solos) != set(on):
        log.append("note: LIGHTS is a subset, so solo_sum will not match 'all' (expected)")
    with open(os.path.join(out, "light_solo.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(log))
    print("\n".join(log))
    if bad:
        print("LIGHT SOLO FAILED: %d render(s)" % bad)
        sys.stdout.flush()
        os._exit(6)
    print("LIGHT SOLO OK")


main()
