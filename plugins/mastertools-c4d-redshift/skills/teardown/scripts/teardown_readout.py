"""teardown_readout.py: read-only readout of how a finished C4D + Redshift scene was built (teardown step 1).

Run with Cinema 4D's c4dpy (no render, no GPU):
  c4dpy teardown_readout.py SCENE=/abs/scene.c4d HERO="Logo Null" OUT=/abs/teardown/readout

Arguments (env):
  SCENE   absolute path to the .c4d (required). Loaded into memory, never saved.
  HERO    name (or 'A > B' path) of the hero object (required). Wrong name: exit 3 with the closest names.
  OUT     output folder (required), outside the scene's folder.
  CAMERA  camera name (default: the scene's render camera).
  FRAME   frame for lights, caches and sections (default: the frame where the hero is most square to camera).
  PARTS   comma list of part names for the depth sections (default: the hero's children; a child null with
          children is opened one level).
  MESH    the baked body to measure (default: the largest polygon object under the hero).
  CUTS    cut lines in hero space, e.g. "y=23,y=-110,x=-10" (default: 3 lines through the hero's box).
  BASE    part whose flat front face is height 0 in the sections (default: the deepest part).
  ONLY    comma list of sections to run (default: all).
  ELEVATE path to the elevate skill's scripts folder, for its render/takes summary. Default: the elevate
          skill beside this one in the same plugin; named skip if it isn't there.

Sections: base, tags, gens, mesh, sections, lights, motion, render, materials, textures. Each prints
'ok', 'skip: <reason>' or 'FAILED'. One failed section never stops the others; the run ends with exit 5
if any section failed. Writes teardown_readout.json and teardown_log.txt into OUT.
"""
import json
import math
import os
import random
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import td_c4d as T  # noqa: E402  (first: exits cleanly outside c4dpy)

import c4d  # noqa: E402

import td_core  # noqa: E402

try:
    import maxon
except Exception:          # older builds
    maxon = None

R, LOG = {}, []


class Skip(Exception):
    """A section that can't apply to this scene (named, not a failure)."""


def run(name, fn):
    try:
        R[name] = fn()
        LOG.append("%-9s ok" % name)
    except Skip as s:
        R[name] = {"skipped": str(s)}
        LOG.append("%-9s skip: %s" % (name, s))
    except Exception:
        R[name] = {"error": traceback.format_exc()}
        LOG.append("%-9s FAILED\n%s" % (name, traceback.format_exc()))


# ---- constant names (step 2: decode, don't guess) -------------------------------------------------------------
CONST = {}
for _k in dir(c4d):
    if _k.isupper() and any(s in _k for s in ("CAP", "BEVEL", "EXTRUDE", "SWEEP", "OUTLINE", "SPLINEMASK", "CONNECT",
                                               "PHONG", "RESAMPLE", "VOLUME", "MESHER", "MG", "LIGHT", "CAMERA",
                                               "RDATA", "REDSHIFT")):
        _v = getattr(c4d, _k)
        if isinstance(_v, int) and _v > 1000:
            CONST.setdefault(_v, []).append(_k)


def val(v):
    if isinstance(v, c4d.Vector):
        return T.vec(v)
    if isinstance(v, float):
        return round(v, 5)
    if isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, c4d.BaseList2D):
        return "<%s>" % v.GetName()
    if isinstance(v, c4d.BaseTime):
        return "t%.4f" % v.Get()
    return None


def params(o):
    """[(group, name, id, constant names, value)] for every readable parameter. Duplicate names keep their IDs."""
    res = []
    desc = o.GetDescription(c4d.DESCFLAGS_DESC_NONE)
    groups = {}
    for bc, descid, _ in desc:
        if descid[0].dtype == c4d.DTYPE_GROUP:
            groups[descid[0].id] = bc[c4d.DESC_NAME]
    for bc, descid, _ in desc:
        name = bc[c4d.DESC_NAME]
        if not name or descid[0].dtype == c4d.DTYPE_GROUP:
            continue
        try:
            v = val(o[descid])
        except Exception:
            v = None
        if v is None or v == "":
            continue
        pid = descid[0].id
        par = bc[c4d.DESC_PARENTGROUP]
        grp = groups.get(par[0].id, "") if par is not None and par.GetDepth() else ""
        try:
            ident = bc[c4d.DESC_IDENT] or ""                 # the parameter's own constant name (exact)
        except Exception:
            ident = ""
        res.append((grp, name, pid, [ident] if ident else CONST.get(pid, []), v))
    # no DESC_IDENT (older builds, some plugins): guess among the constants that share the ID
    return [(g, n, i, td_core.pick_constants(c, [r[3] for r in res]), v) for g, n, i, c, v in res]


def keep(ps):
    return [p for p in ps if p[0] not in ("Basic", "Coordinates")]


def pid(name, fallback):
    return getattr(c4d, name, fallback)


# ---- load ------------------------------------------------------------------------------------------------------
SCENE = T.env("SCENE", required=True)
HERO = T.env("HERO", required=True)
OUT = T.out_dir(SCENE)
doc = T.load(SCENE)
objs = list(T.walk(doc.GetFirstObject()))
hero = T.find(objs, HERO, "Hero")
cam_name = T.env("CAMERA")
cam = T.find(objs, cam_name, "Camera") if cam_name else T.render_camera(doc, objs)
F0, F1, FPS = T.frame_range(doc)
ONLY = [s.strip() for s in (T.env("ONLY") or "").split(",") if s.strip()]
try:
    CUTS = td_core.parse_cuts(T.env("CUTS")) if T.env("CUTS") else None
except ValueError as e:
    T.fail(2, str(e))
PART_NAMES = [p.strip() for p in (T.env("PARTS") or "").split(",") if p.strip()]
for _p in PART_NAMES:
    T.find(objs, _p, "Part")
if T.env("MESH"):
    T.find(objs, T.env("MESH"), "Mesh")
if T.env("BASE"):
    T.find(objs, T.env("BASE"), "Base part")
print("teardown readout: scene=%s hero=%s camera=%s frames %d-%d @%s fps"
      % (os.path.basename(SCENE), T.path(hero), cam.GetName() if cam else "none", F0, F1, FPS))


def hero_frame_state():
    """Hero centre (world), hero facing normal (-z, logos face the camera), box in hero space, world width."""
    box, ctr_local = T.hero_box(hero)
    Lm = hero.GetMg()
    width = (box[1][0] - box[0][0]) * Lm.v1.GetLength() if box else None
    return Lm, box, Lm * c4d.Vector(*ctr_local), c4d.Vector(*ctr_local), width


# ---- motion first: it picks the readout frame ------------------------------------------------------------------
def s_motion():
    keyed = {}
    for o in objs:
        trs = o.GetCTracks()
        if not trs:
            continue
        keyed[T.path(o)] = []
        for tr in trs:
            cv = tr.GetCurve()
            ks = []
            for i in range(cv.GetKeyCount()):
                k = cv.GetKey(i)
                ks.append({"f": round(k.GetTime().Get() * FPS, 2), "v": val(k.GetValue()), "interp": k.GetInterpolation(),
                           "tl": [round(k.GetTimeLeft().Get() * FPS, 2), round(k.GetValueLeft(), 4)],
                           "tr": [round(k.GetTimeRight().Get() * FPS, 2), round(k.GetValueRight(), 4)]})
            keyed[T.path(o)].append({"track": tr.GetName(), "keys": ks})
    per = []
    hfov = T.camera_hfov(cam, doc) if cam else None
    for f in range(F0, F1 + 1):
        T.at(doc, f)
        Lm, box, ctr, _, width = hero_frame_state()
        row = {"f": f, "hero": {"pos": T.vec(Lm.off), "hpb_deg": T.hpb_deg(Lm), "centre": T.vec(ctr)}}
        if cam:
            cm = cam.GetMg()
            dist = (ctr - cm.off).GetLength()
            row["camera"] = {"pos": T.vec(cm.off), "hpb_deg": T.hpb_deg(cm)}
            row["cam_to_hero"] = round(dist, 2)
            row["face_angle_deg"] = td_core.face_angle(T.tup(-Lm.v3), T.tup(cm.off - ctr))
            if width and hfov:
                row["hero_screen_width"] = td_core.screen_width(width, dist, hfov)
        per.append(row)
    cp = {}
    if cam:
        for p in keep(params(cam)):
            cp["%s/%s [%d]" % (p[0], p[1], p[2])] = p[4]
    sq = td_core.most_square(per)
    return {"frames": [F0, F1], "fps": FPS, "frame_count": F1 - F0 + 1, "camera": T.path(cam) if cam else None,
            "hfov_deg": round(hfov, 3) if hfov else None, "most_square_frame": sq, "keys": keyed, "per_frame": per,
            "camera_params": cp,
            "notes": ["face angle: hero's -z axis vs the line to the camera; 0 = square to camera",
                      "screen width: hero box width / frame width at the hero's distance"]}


if not ONLY or "motion" in ONLY or not T.env("FRAME"):
    run("motion", s_motion)
FRAME = T.env("FRAME")
if FRAME is not None:
    try:
        FRAME = int(FRAME)
    except ValueError:
        T.fail(2, "FRAME must be a whole frame number, got %r" % FRAME)
else:
    FRAME = (R.get("motion") or {}).get("most_square_frame")
    if FRAME is None:
        FRAME = F0
T.at(doc, FRAME)
Lm, BOX, CTR, CTR_LOCAL, HERO_W = hero_frame_state()
Linv = ~Lm
R["meta"] = {"scene": os.path.basename(SCENE), "hero": T.path(hero), "camera": T.path(cam) if cam else None,
             "readout_frame": FRAME, "frames": [F0, F1], "fps": FPS,
             "hero_box_local": [list(T.tup(BOX[0])), list(T.tup(BOX[1]))] if BOX else None, "hero_centre_local": list(T.tup(CTR_LOCAL)),
             "hero_width_world": round(HERO_W, 3) if HERO_W else None,
             "c4d_version": c4d.GetC4DVersion(), "labels": "every value here is M (this scene only)"}
try:
    import redshift
    R["meta"]["redshift_core"] = redshift.GetCoreVersion()
except Exception:
    R["meta"]["redshift_core"] = None


# ---- sections --------------------------------------------------------------------------------------------------
def s_base():
    ep = T.env("ELEVATE") or os.path.join(os.path.dirname(T.HERE), "..", "elevate", "scripts")
    if not os.path.isfile(os.path.join(ep, "c4d_readout.py")):
        raise Skip("elevate's c4d_readout.py not found at %s (its render and takes summary is optional)" % ep)
    sys.path.insert(0, ep)
    import c4d_readout
    return {"render": c4d_readout.render_info(doc), "takes": c4d_readout.takes(doc)}


def s_tags():
    out = []
    for o in objs:
        for t in o.GetTags():
            if t.GetType() == c4d.Ttexture:
                m = t[c4d.TEXTURETAG_MATERIAL]
                ml = t.GetMl()
                out.append({"obj": T.path(o), "tag": "Material", "mat": m.GetName() if m else None,
                            "proj": t[c4d.TEXTURETAG_PROJECTION], "sel": t[c4d.TEXTURETAG_RESTRICTION],
                            "tile": [t[c4d.TEXTURETAG_TILESX], t[c4d.TEXTURETAG_TILESY]],
                            "offset": [t[c4d.TEXTURETAG_OFFSETX], t[c4d.TEXTURETAG_OFFSETY]],
                            "ml": [val(ml.off), val(ml.v1), val(ml.v2)]})
            elif t.GetTypeName() not in ("Vector Import Info",):
                ps = params(t)
                out.append({"obj": T.path(o), "tag": t.GetTypeName(), "params": [p for p in ps if p[0] not in ("Basic", "")] or ps})
    return out


def s_gens():
    out = []
    for o in objs:
        if isinstance(o, c4d.PolygonObject) or o.GetType() == c4d.Onull:
            continue
        if isinstance(o, c4d.SplineObject):
            out.append({"obj": T.path(o), "type": o.GetTypeName(), "pts": o.GetPointCount(), "segs": o.GetSegmentCount(),
                        "spline_type": o[c4d.SPLINEOBJECT_TYPE], "interp": o[c4d.SPLINEOBJECT_INTERPOLATION],
                        "sub": o[c4d.SPLINEOBJECT_SUB], "angle": val(o[c4d.SPLINEOBJECT_ANGLE]), "closed": o.IsClosed()})
            continue
        out.append({"obj": T.path(o), "type": o.GetTypeName(), "type_id": o.GetType(), "params": keep(params(o))})
    return out


def s_mesh():
    name = T.env("MESH")
    body = T.find(objs, name, "Mesh") if name else (T.poly_objects(hero) or [None])[0]
    if body is None:
        raise Skip("no polygon object under the hero (it is all generators; see gens)")
    pts, polys = body.GetAllPoints(), body.GetAllPolygons()
    if not polys:
        raise Skip("%s has no polygons" % body.GetName())
    tri = sum(1 for p in polys if p.c == p.d)
    rnd = random.Random(1)
    sample = rnd.sample(polys, min(20000, len(polys)))
    scale = body.GetMg().v1.GetLength()          # world edge = local edge x this (hero scale shows up here)
    el_local = [(pts[p.a] - pts[p.b]).GetLength() for p in sample]
    el = [e * scale for e in el_local]
    hist = {}
    cnt = {}
    for p in polys:
        for i in ((p.a, p.b, p.c) if p.c == p.d else (p.a, p.b, p.c, p.d)):
            cnt[i] = cnt.get(i, 0) + 1
    for v in cnt.values():
        hist[v] = hist.get(v, 0) + 1
    mg = body.GetMg()
    slopes = {}
    for p in sample:
        a, b, c = mg * pts[p.a], mg * pts[p.b], mg * pts[p.c]
        n = (b - a).Cross(c - a)
        if n.GetLength() == 0:
            continue
        n = Linv.MulV(n).GetNormalized()
        k = int(math.degrees(math.acos(max(-1.0, min(1.0, abs(n.z))))) // 10) * 10
        slopes[k] = slopes.get(k, 0) + 1
    return {"obj": T.path(body), "points": len(pts), "polys": len(polys), "tris": tri, "quads": len(polys) - tri,
            "edge_len_world": td_core.percentiles(el), "edge_len_local": td_core.percentiles(el_local),
            "object_scale": round(scale, 4), "valence_hist": dict(sorted(hist.items())),
            "slope_hist_deg": dict(sorted(slopes.items())),
            "tags": [(t.GetTypeName(), params(t)[:12]) for t in body.GetTags()],
            "notes": ["slope = each face's angle away from facing the camera; 0 = flat front",
                      "edge length p50 is close to a remesher's voxel size (trap 2: measure, don't name the tool)",
                      "edge_len_local is in the mesh's own units, as the modelling tool saw it"]}


def part_list():
    if PART_NAMES:
        return {n: T.find(objs, n, "Part") for n in PART_NAMES}
    parts = {}
    for o in hero.GetChildren():
        if o.GetType() == c4d.Onull and o.GetChildren():
            for c in o.GetChildren():
                parts["%s > %s" % (o.GetName(), c.GetName())] = c
        else:
            parts[o.GetName()] = o
    if not parts:
        parts[hero.GetName()] = hero
    return parts


def s_sections():
    if not BOX:
        raise Skip("hero has no built geometry at frame %d" % FRAME)
    cuts = CUTS or td_core.auto_cuts(BOX)
    out, allpts = {}, {}
    for pname, o in part_list().items():
        pts = T.part_points(o, Linv)
        if not pts:
            continue
        allpts[pname] = pts
        for label, axis, v0 in cuts:
            rows = td_core.section(pts, axis, v0)
            if rows:
                out.setdefault(label, {})[pname] = rows
    if not out:
        raise Skip("no part geometry crosses the cut lines %s" % [c[0] for c in cuts])
    ranges = td_core.section_ranges(out)
    base = T.env("BASE")
    if base:
        bp = [p for p in allpts if p == base or p.endswith("> " + base)]
        if not bp:
            raise ValueError("BASE '%s' is not one of the section parts: %s" % (base, sorted(allpts)))
        base = bp[0]
    else:
        base = max(ranges, key=lambda p: ranges[p]["depth"]) if ranges else None
    face = td_core.base_face(allpts[base]) if base else None
    ranges = td_core.section_ranges(out, face)
    tallest, deepest = td_core.tallest_and_deepest(ranges)
    return {"frame": FRAME, "cuts": [[c[0], c[1], c[2]] for c in cuts], "base_part": base,
            "base_face_z": None if face is None else round(face, 3), "ranges": ranges,
            "tallest": tallest, "deepest": deepest, "profiles": out,
            "notes": ["profiles: [position along the cut, front z, back z] in hero space; camera side = -z",
                      "height_top = base face z - part front z (how far a part stands proud of the base)"]}


def light_numbers(o):
    """Intensity, EV, Normalize and energy, read by ID (duplicate names, trap 10). Dome lights use their own IDs."""
    def g(name, fb):
        try:
            return o[pid(name, fb)]
        except Exception:
            return None
    ltype = g("REDSHIFT_LIGHT_TYPE", 10000)
    dome = ltype == pid("REDSHIFT_LIGHT_TYPE_DOME", 4)
    if dome:
        inten, ev, norm = g("REDSHIFT_LIGHT_DOME_MULTIPLIER", 12024), g("REDSHIFT_LIGHT_DOME_EXPOSURE0", 12015), None
    else:
        inten = g("REDSHIFT_LIGHT_PHYSICAL_INTENSITY", 11004)
        ev = g("REDSHIFT_LIGHT_PHYSICAL_EXPOSURE", 11022)
        norm = g("REDSHIFT_LIGHT_PHYSICAL_NORMALIZE", 11014)
    e = td_core.energy(inten, ev) if isinstance(inten, (int, float)) and isinstance(ev, (int, float)) else None
    size = [g("REDSHIFT_LIGHT_PHYSICAL_AREA_SIZEX", 11016), g("REDSHIFT_LIGHT_PHYSICAL_AREA_SIZEY", 11017)]
    return {"rs_type": ltype, "dome": dome, "intensity": val(inten), "ev": val(ev), "normalize": val(norm),
            "energy": None if e is None else round(e, 4),
            "energy_valid": bool(e is not None and not norm),
            "size_xy": [val(s) for s in size], "spread": val(g("REDSHIFT_LIGHT_PHYSICAL_AREA_SPREAD", 11023))}


def linking(o):
    """Light linking: mode and the objects in the include/exclude list (trap 5, 6)."""
    mid, lid = getattr(c4d, "REDSHIFT_LIGHT_EXCLUSION_MODE", None), getattr(c4d, "REDSHIFT_LIGHT_EXCLUSION_LIST", None)
    if mid is None or lid is None:
        return {"note": "this build has no REDSHIFT_LIGHT_EXCLUSION_* constants"}
    try:
        mode, lst = o[mid], o[lid]
    except Exception as e:
        return {"error": str(e)}
    names = []
    if lst is not None:
        for i in range(lst.GetObjectCount()):
            x = lst.ObjectFromIndex(doc, i)
            names.append(T.path(x) if x else "<missing object>")
    return {"mode": mode, "mode_names": CONST.get(mode, [])[:2], "objects": names}


def s_lights():
    out = []
    ctr_l = T.tup(CTR_LOCAL)
    for o in objs:
        if o.GetType() not in RS_LIGHT_TYPES and "Light" not in (o.GetTypeName() or ""):
            continue
        mg = o.GetMg()
        rel = Linv * mg.off
        az, el, dist = td_core.light_angles(T.tup(rel), ctr_l)
        fwd = Linv.MulV(mg.v3).GetNormalized()
        aim = (CTR_LOCAL - rel).GetNormalized() if (CTR_LOCAL - rel).GetLength() else c4d.Vector(0)
        tracks = []
        for tr in o.GetCTracks():
            cv = tr.GetCurve()
            tracks.append({"track": tr.GetName(), "keys": [(round(cv.GetKey(i).GetTime().Get() * FPS, 2),
                                                             val(cv.GetKey(i).GetValue()), cv.GetKey(i).GetInterpolation())
                                                            for i in range(cv.GetKeyCount())]})
        entry = {"obj": T.path(o), "type": o.GetTypeName(), "enabled": o[c4d.ID_BASEOBJECT_GENERATOR_FLAG],
                 "hero_local_pos": T.vec(rel), "dist_to_hero": dist, "azimuth_deg": az, "elevation_deg": el,
                 "aim_dot": round(fwd.Dot(aim), 3), "params": keep(params(o)), "tracks": tracks}
        if o.GetType() in T.RS_LIGHT_IDS:
            entry.update(light_numbers(o))
            entry["linking"] = linking(o)
        out.append(entry)
    if not out:
        raise Skip("no lights in the scene")
    # same spot twice = probably light linking (trap 5)
    pairs = []
    for i, a in enumerate(out):
        for b in out[i + 1:]:
            if math.dist(a["hero_local_pos"], b["hero_local_pos"]) < 0.5:
                pairs.append([a["obj"], b["obj"]])
    return {"frame": FRAME, "hero_centre_world": T.vec(CTR), "lights": out, "same_spot_pairs": pairs,
            "notes": ["azimuth 0 = straight in front of the hero, + = hero's right; elevation + = above",
                      "energy = intensity x 2^EV; only comparable when normalize is off (energy_valid)"]}


RS_LIGHT_TYPES = T.RS_LIGHT_IDS + (c4d.Olight,)


def s_render():
    rd = doc.GetActiveRenderData()
    out = {"render_data": [(p[0], p[1], p[2], p[4]) for p in params(rd)][:250], "video_posts": []}
    vp = rd.GetFirstVideoPost()
    while vp:
        entry = {"name": vp.GetName(), "type": vp.GetType()}
        if vp.GetType() == T.RS_VIDEOPOST:
            entry["params"] = [(p[0], p[1], p[2], p[3], p[4]) for p in params(vp)]
            try:
                import redshift
                aovs = redshift.RendererGetAOVs(vp)
                entry["aovs"] = [{"type": a.GetParameter(c4d.REDSHIFT_AOV_TYPE), "name": a.GetParameter(c4d.REDSHIFT_AOV_NAME),
                                  "enabled": a.GetParameter(c4d.REDSHIFT_AOV_ENABLED),
                                  "file": a.GetParameter(c4d.REDSHIFT_AOV_FILE_ENABLED)} for a in aovs]
            except Exception as e:
                entry["aovs_error"] = str(e)
        out["video_posts"].append(entry)
        vp = vp.GetNext()
    out["notes"] = ["values only: the redshift skill judges them (its ledger wins)",
                    "parameters with the same name (e.g. Denoising) differ by ID: the third field"]
    return out


def s_materials():
    if maxon is None:
        raise Skip("maxon module not available in this build")
    out = {}
    m, idx = doc.GetFirstMaterial(), 0
    space = maxon.Id("com.redshift3d.redshift4c4d.class.nodespace")
    while m:
        key = "%02d %s" % (idx, m.GetName())
        idx += 1
        try:
            g = maxon.GraphDescription.GetGraph(m, nodeSpaceId=space)
            nodes, wires = [], []
            for n in g.GetViewRoot().GetInnerNodes(maxon.NODE_KIND.NODE, False):
                aid = str(n.GetValue("net.maxon.node.attribute.assetid")).split("nodes.core.")[-1].split(",")[0]
                vals = {}
                for p in n.GetInputs().GetChildren():
                    port = str(p.GetId()).split(".")[-1]
                    try:
                        conns = p.GetConnections(maxon.PORT_DIR.INPUT)
                        if conns:
                            for c in conns:
                                src = c[0].GetAncestor(maxon.NODE_KIND.NODE)
                                sid = str(src.GetValue("net.maxon.node.attribute.assetid")).split("nodes.core.")[-1].split(",")[0]
                                wires.append("%s.%s -> %s.%s" % (sid, str(c[0].GetId()).split(".")[-1], aid, port))
                            continue
                        v = p.GetPortValue()
                        if v is not None and len(str(v)) < 120:
                            vals[port] = str(v)
                    except Exception:
                        pass
                nodes.append({"node": aid, "values": vals})
            out[key] = {"nodes": nodes, "wires": wires}
        except Exception as e:
            out[key] = {"not_redshift_nodes": str(e)[:200], "type": m.GetTypeName()}
        m = m.GetNext()
    if not out:
        raise Skip("no materials")
    return out


def s_textures():
    lst = []
    c4d.documents.GetAllAssetsNew(doc, False, "", c4d.ASSETDATA_FLAG_TEXTURESONLY, lst)
    if not lst:
        raise Skip("no texture assets")
    return [{"file": str(a.get("filename")), "exists": a.get("exists"),
             "owner": a.get("owner").GetName() if a.get("owner") else None} for a in lst]


for _name, _fn in (("base", s_base), ("tags", s_tags), ("gens", s_gens), ("mesh", s_mesh), ("sections", s_sections),
                   ("lights", s_lights), ("render", s_render), ("materials", s_materials), ("textures", s_textures)):
    if ONLY and _name not in ONLY:
        continue
    T.at(doc, FRAME)
    run(_name, _fn)
if ONLY and "motion" not in ONLY and "motion" in R:
    LOG.append("motion    ok (run to pick the readout frame)")

with open(os.path.join(OUT, "teardown_readout.json"), "w", encoding="utf-8") as fh:
    json.dump(R, fh, indent=1, default=str)
with open(os.path.join(OUT, "teardown_log.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG))
print("readout frame: %d" % FRAME)
print("\n".join(line.splitlines()[0] for line in LOG))
failed = [line.split()[0] for line in LOG if "FAILED" in line.splitlines()[0]]
if failed:
    print("SECTIONS FAILED: %s" % ", ".join(failed))
    sys.stdout.flush()
    os._exit(5)
print("TEARDOWN READOUT OK")
