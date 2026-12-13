"""closeup.py: close cameras on the hero along its own axes (teardown step 4). Draft renders, 640 only. Never saves.

  c4dpy closeup.py SCENE=/abs/scene.c4d HERO="Logo" OUT=/abs/teardown/closeup MODE=clay

Arguments (env):
  SCENE, HERO (required; a wrong hero name stops with exit 3 before any render)
  OUT     output folder (required), outside the scene's folder
  MODE    beauty (the scene's own materials) or clay (one clay material on every material tag). Default beauty
  VIEWS   comma list of yaw:pitch[:name] in degrees round the hero's own axes (0:0 = straight in front).
          Default front 0:0, orbit40 40:15, graze75 75:8 (graze shows depths, orbit shows layer heights)
  CAMERA  camera to copy lens settings from (default: the render camera). FRAME (default: most square)
  SIZE    square image size, 640 at most (default 640). DROP_POSTS (default "Magic Bullet", trap 11)
Writes <mode>_<view>_f<frame>.png (+ .f32 floats) and closeup_<mode>.txt into OUT. Exit 6 if a render fails.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import td_c4d as T  # noqa: E402  (first: exits cleanly outside c4dpy)

DEFAULT_VIEWS = "0:0:front,40:15:orbit40,75:8:graze75"


def parse_views(text):
    out = []
    for v in [x.strip() for x in text.split(",") if x.strip()]:
        bits = v.split(":")
        try:
            yaw, pitch = float(bits[0]), float(bits[1])
        except (ValueError, IndexError):
            T.fail(2, "VIEWS entry %r: use yaw:pitch[:name]" % v)
        out.append((yaw, pitch, bits[2] if len(bits) > 2 else "y%gp%g" % (yaw, pitch)))
    return out


def main():
    mode = (T.env("MODE") or "beauty").lower()
    if mode not in ("beauty", "clay"):
        T.fail(2, "MODE must be beauty or clay")
    views = parse_views(T.env("VIEWS") or DEFAULT_VIEWS)
    size = T.size_arg()
    s = T.setup_probe()                       # wrong HERO exits 3 here, before any render
    doc, out = s["doc"], s["out"]
    log = ["scene %s | hero %s | frame %d" % (os.path.basename(s["scene"]), T.path(s["hero"]), s["frame"])]
    log += T.prep_render(doc, size, size)
    if mode == "clay":
        import c4d
        clay = T.clay_material(doc, "Teardown clay")
        n = 0
        for o in s["objs"]:
            for t in o.GetTags():
                if t.GetType() == c4d.Ttexture:
                    t[c4d.TEXTURETAG_MATERIAL] = clay
                    n += 1
        log.append("clay on %d material tags (in memory)" % n)
    hfov = T.camera_hfov(s["cam"], doc) if s["cam"] else 41.8
    dist = T.frame_distance(s["half"], hfov)
    log.append("camera distance %.1f (hero half-size %.1f, field %.1f deg)" % (dist, s["half"], hfov))
    bad = 0
    for yaw, pitch, name in views:
        T.view_camera(doc, s["cam"], s["ctr"], s["mg"], yaw, pitch, dist, name)
        path = os.path.join(out, "%s_%s_f%d.png" % (mode, name, s["frame"]))
        try:
            ok, secs = T.render_view(doc, path, frame=s["frame"], fps=s["fps"])
        except Exception:
            ok, secs = False, 0.0
            log.append(traceback.format_exc())
        bad += 0 if ok else 1
        log.append("%s %s yaw %g pitch %g ok=%s %.1fs" % (mode, name, yaw, pitch, ok, secs))
    with open(os.path.join(out, "closeup_%s.txt" % mode), "w", encoding="utf-8") as fh:
        fh.write("\n".join(log))
    print("\n".join(log))
    if bad:
        print("CLOSEUP FAILED: %d render(s)" % bad)
        sys.stdout.flush()
        os._exit(6)
    print("CLOSEUP OK")


main()
