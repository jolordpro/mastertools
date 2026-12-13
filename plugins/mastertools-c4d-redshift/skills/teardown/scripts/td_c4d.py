"""td_c4d.py: shared Cinema 4D helpers for the teardown scripts (runs inside c4dpy only).

Nothing here writes to the scene file. Scenes load into memory and are never saved.
Arguments arrive as KEY=VALUE, either in the environment or after the script on the c4dpy command line
(both work; the command line wins). OUT=<folder> names the output folder.
Failure codes (os._exit, because c4dpy turns sys.exit(n) into 1, trap 14):
  2 = bad or missing argument, 3 = named object not found, 4 = scene would not load,
  5 = a render would write outside OUT (AOV file output could not be switched off).
"""
import math
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    import c4d  # noqa: E402
except ImportError:
    print("TEARDOWN FAILED (2): run this with Cinema 4D's c4dpy, not python3")
    sys.stdout.flush()
    os._exit(2)

import td_core  # noqa: E402


def _argv_to_env(argv):
    """KEY=VALUE pairs after the script (upper-case keys only) become environment values for env()."""
    for a in argv:
        k, sep, v = a.partition("=")
        if sep and k and k.replace("_", "").isalnum() and k.upper() == k:
            os.environ[k] = v


_argv_to_env(sys.argv[1:])

RS_LIGHT_IDS = (1036751, 1038653)
RS_VIDEOPOST = 1036219


def fail(code, msg):
    """Print a named failure and stop with its code (os._exit: c4dpy maps sys.exit to 1)."""
    print("TEARDOWN FAILED (%d): %s" % (code, msg))
    sys.stdout.flush()
    os._exit(code)


def env(name, default=None, required=False):
    v = os.environ.get(name, "").strip()
    if not v:
        if required:
            fail(2, "%s is required (pass %s=<value>)" % (name, name))
        return default
    return v


def vec(v):
    return [round(v.x, 4), round(v.y, 4), round(v.z, 4)]


def tup(v):
    """A c4d.Vector (or any 3-sequence) as a plain tuple, for JSON."""
    return (v.x, v.y, v.z) if hasattr(v, "x") else tuple(v)


def walk(o):
    while o:
        yield o
        for c in walk(o.GetDown()):
            yield c
        o = o.GetNext()


def path(o):
    p, n = o.GetUp(), [o.GetName()]
    while p:
        n.append(p.GetName())
        p = p.GetUp()
    return " > ".join(reversed(n))


def load(scene):
    """Load a scene into memory (objects + materials), make it active, never save it."""
    if not os.path.isfile(scene):
        fail(4, "scene not found: %s" % scene)
    doc = c4d.documents.LoadDocument(scene, c4d.SCENEFILTER_OBJECTS | c4d.SCENEFILTER_MATERIALS)
    if doc is None:
        fail(4, "scene would not load: %s" % scene)
    c4d.documents.InsertBaseDocument(doc)
    c4d.documents.SetActiveDocument(doc)
    return doc


def find(objs, name, kind="Object"):
    """One object by exact name, or by full path ('A > B'). Wrong name -> exit 3 with the closest names."""
    hits = [o for o in objs if o.GetName() == name] or [o for o in objs if path(o) == name]
    if not hits:
        fail(3, td_core.not_found_message(kind, name, [o.GetName() for o in objs]))
    if len(hits) > 1:
        print("note: %d objects named '%s'; using %s" % (len(hits), name, path(hits[0])))
    return hits[0]


RS_CAMERA = 1057516   # Redshift camera object (c4d.Orscamera); scenes may use it instead of the C4D camera
CAMERA_TYPES = (c4d.Ocamera, RS_CAMERA)


def render_camera(doc, objs):
    """The camera the scene renders through: the active view camera, else the first camera object."""
    try:
        bd = doc.GetRenderBaseDraw() or doc.GetActiveBaseDraw()
        cam = bd.GetSceneCamera(doc) if bd else None
        if cam is not None and cam.GetType() in CAMERA_TYPES:
            return cam
    except Exception:
        pass
    cams = [o for o in objs if o.GetType() in CAMERA_TYPES]
    return cams[0] if cams else None


def frame_range(doc):
    fps = doc.GetFps()
    rd = doc.GetActiveRenderData()
    try:
        f0, f1 = rd[c4d.RDATA_FRAMEFROM].GetFrame(fps), rd[c4d.RDATA_FRAMETO].GetFrame(fps)
    except Exception:
        f0, f1 = doc.GetMinTime().GetFrame(fps), doc.GetMaxTime().GetFrame(fps)
    return f0, f1, fps


def at(doc, f):
    """Go to frame f and build caches (trap 4)."""
    doc.SetTime(c4d.BaseTime(f, doc.GetFps()))
    doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_NONE)


def part_points(o, Linv, step=1.5):
    """Every visible polygon edge under `o`, densified (trap 1), in hero space (Linv = inverse hero matrix)."""
    pts = []

    def visit(x, mg):
        cache = x.GetDeformCache() or x.GetCache()
        if cache is not None:
            y = cache
            while y:
                visit(y, mg * y.GetMl())
                y = y.GetNext()
            return
        if isinstance(x, c4d.PolygonObject) and x.GetPolygonCount():
            m = Linv * mg
            P = x.GetAllPoints()
            for poly in x.GetAllPolygons():
                q = [m * P[poly.a], m * P[poly.b], m * P[poly.c]] + ([] if poly.c == poly.d else [m * P[poly.d]])
                pts.extend(td_core.densify([tup(v) for v in q], step))
        c = x.GetDown()
        while c:
            visit(c, mg * c.GetMl())
            c = c.GetNext()

    visit(o, o.GetMg())
    return pts


def poly_objects(o):
    """Polygon objects at or under `o` (scene objects, not caches), largest first."""
    out = [x for x in walk_children(o) if isinstance(x, c4d.PolygonObject)]
    return sorted(out, key=lambda x: -x.GetPolygonCount())


def walk_children(o):
    yield o
    c = o.GetDown()
    while c:
        for x in walk_children(c):
            yield x
        c = c.GetNext()


def hero_box(hero):
    """Hero bounding box and centre in hero space, from its built geometry."""
    pts = part_points(hero, ~hero.GetMg(), step=1e9)
    box = td_core.bbox(pts)
    return box, (td_core.centre(box) if box else (0.0, 0.0, 0.0))


def hpb_deg(mg):
    """Heading, pitch, bank in degrees. MatrixToHPB returns a Vector (trap 13)."""
    v = c4d.utils.MatrixToHPB(mg)
    return [round(math.degrees(v.x), 2), round(math.degrees(v.y), 2), round(math.degrees(v.z), 2)]


def camera_hfov(cam, doc):
    """Horizontal field of view in degrees, from the camera's own field, else focal length and aperture."""
    if cam.GetType() == RS_CAMERA:
        try:
            return td_core.hfov_deg(cam[c4d.RSCAMERAOBJECT_FOCAL_LENGTH], cam[c4d.RSCAMERAOBJECT_SENSOR_SIZE_FLOAT] or 36.0)
        except Exception:
            return None
    try:
        fov = cam[c4d.CAMERAOBJECT_FOV]
        if fov:
            return math.degrees(fov)
    except Exception:
        pass
    try:
        return td_core.hfov_deg(cam[c4d.CAMERA_FOCUS], cam[c4d.CAMERAOBJECT_APERTURE] or 36.0)
    except Exception:
        return None


def drop_posts(doc, names):
    """Remove video posts whose names contain any of `names` from the in-memory scene (trap 11). Returns what went."""
    rd = doc.GetActiveRenderData()
    gone = []
    vp = rd.GetFirstVideoPost()
    while vp:
        nxt = vp.GetNext()
        if any(n.strip() and n.strip().lower() in vp.GetName().lower() for n in names):
            gone.append(vp.GetName())
            vp.Remove()
        vp = nxt
    return gone


# ---- probe renders (closeup.py, light_solo.py) -----------------------------------------------------------------
def out_dir(scene=None):
    """The output folder: OUT (or OUTDIR), created if missing. Never the scene's own folder or a folder inside it (law 1)."""
    out = os.environ.get("OUT") or os.environ.get("OUTDIR")
    if not out:
        fail(2, "OUT is required (pass OUT=<folder for results>, outside the scene's folder)")
    out = os.path.abspath(os.path.expanduser(out))
    sd = os.path.realpath(os.path.dirname(os.path.abspath(scene))) if scene else None
    ro = os.path.realpath(out)
    if sd and (ro == sd or ro.startswith(sd + os.sep)):
        fail(2, "OUT is the scene's own folder or inside it; pick a folder outside it (teardown never writes beside the scene)")
    try:
        os.makedirs(out, exist_ok=True)
    except OSError as e:
        fail(2, "OUT could not be created: %s" % e)
    return out


def prep_render(doc, w, h):
    """Probe render data in memory: drop plug-in posts (trap 11), switch off saving (trap 15), one frame,
    w x h (640 long side at most). Sampling stays as the scene has it. Returns log lines."""
    if max(w, h) > 640:
        fail(2, "teardown probes render 640 long side at most (asked %dx%d)" % (w, h))
    lines = []
    gone = drop_posts(doc, (os.environ.get("DROP_POSTS") or "Magic Bullet").split(","))
    if gone:
        lines.append("dropped video posts (in memory): %s" % ", ".join(gone))
    rd = doc.GetActiveRenderData()
    rd[c4d.RDATA_SAVEIMAGE] = False
    rd[c4d.RDATA_MULTIPASS_SAVEIMAGE] = False
    rd[c4d.RDATA_FRAMESEQUENCE] = c4d.RDATA_FRAMESEQUENCE_CURRENTFRAME
    rd[c4d.RDATA_XRES] = float(w)
    rd[c4d.RDATA_YRES] = float(h)
    rd[c4d.RDATA_FILMASPECT] = float(w) / float(h)
    lines.append(aov_files_off(doc))
    lines.append("render %d x %d, scene's own sampling (lower it in the scene if probes run slow)" % (w, h))
    return lines


def redshift_posts(rd):
    """How many Redshift video posts the render data holds."""
    n, vp = 0, rd.GetFirstVideoPost()
    while vp:
        n += vp.GetType() == RS_VIDEOPOST
        vp = vp.GetNext()
    return n


def render_view(doc, path, frame=None, fps=25):
    """Render the active camera at one frame. Writes the linear render floats as <path minus .png>.f32
    ("F32 w h\\n" header, then w*h*3 little-endian floats, read by td_core.read_f32) and a PNG through the
    document's own OCIO view transform. Returns (ok, seconds). Never touches the scene's own output paths."""
    rd = doc.GetActiveRenderData()
    if redshift_posts(rd) > 1:
        raise RuntimeError("render data holds more than one Redshift video post; remove the extra one first")
    if frame is not None:
        doc.SetTime(c4d.BaseTime(frame, fps))
    doc.ExecutePasses(None, True, True, True, c4d.BUILDFLAGS_NONE)
    w, h = int(rd[c4d.RDATA_XRES]), int(rd[c4d.RDATA_YRES])
    bmp = c4d.bitmaps.MultipassBitmap(w, h, c4d.COLORMODE_RGBf)
    bmp.AddChannel(True, True)
    data = rd.GetDataInstance().GetClone(c4d.COPYFLAGS_NONE)
    data[c4d.RDATA_FRAMESEQUENCE] = c4d.RDATA_FRAMESEQUENCE_CURRENTFRAME
    t0 = time.time()
    res = c4d.documents.RenderDocument(doc, data, bmp, c4d.RENDERFLAGS_EXTERNAL | c4d.RENDERFLAGS_NODOCUMENTCLONE)
    secs = round(time.time() - t0, 1)
    row, raw = bytearray(w * 12), bytearray()
    for y in range(h):
        bmp.GetPixelCnt(0, y, w, row, 12, c4d.COLORMODE_RGBf, c4d.PIXELCNT_0)
        raw += bytes(row)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path[:-4] + ".f32", "wb") as fh:
        fh.write(("F32 %d %d\n" % (w, h)).encode())
        fh.write(raw)
    vals = struct.unpack("<%df" % (w * h * 3), bytes(raw))
    cols = [c4d.Vector(vals[i], vals[i + 1], vals[i + 2]) for i in range(0, len(vals), 3)]
    view = doc.GetColorConverter().TransformColors(cols, c4d.COLORSPACETRANSFORMATION_OCIO_RENDERING_TO_VIEW)
    png = c4d.bitmaps.BaseBitmap()
    png.Init(w, h, 24)
    q = bytes(int(max(0.0, min(1.0, v)) * 255 + 0.5) for col in view for v in (col.x, col.y, col.z))
    for y in range(h):
        png.SetPixelCnt(0, y, w, bytearray(q[y * w * 3:(y + 1) * w * 3]), 3, c4d.COLORMODE_RGB, c4d.PIXELCNT_0)
    saved = png.Save(path, c4d.FILTER_PNG)
    return res == c4d.RENDERRESULT_OK and saved == c4d.IMAGERESULT_OK, secs


def clay_material(doc, name):
    """One clay material for every tag: a node material with Redshift's default graph, else a plain C4D
    material. Inserted in the in-memory document only. Returns the material."""
    m = c4d.BaseMaterial(c4d.Mmaterial)
    m.SetName(name)
    try:
        import maxon
        m.GetNodeMaterialReference().CreateDefaultGraph(maxon.Id("com.redshift3d.redshift4c4d.class.nodespace"))
    except Exception as e:                      # older builds or no Redshift: a plain material still reads as clay
        print("note: clay uses a plain material (%s)" % e)
    doc.InsertMaterial(m)
    return m


def size_arg():
    """SIZE from the environment: a whole number, 640 at most (default 640). Anything else stops with exit 2."""
    raw = os.environ.get("SIZE") or "640"
    try:
        size = int(raw)
    except ValueError:
        fail(2, "SIZE must be a whole number of pixels (got %r)" % raw)
    if not 16 <= size <= 640:
        fail(2, "SIZE must be 16 to 640 (got %d)" % size)
    return size


def aov_files_off(doc):
    """Probes must never write outside OUT. Redshift AOVs with their own file output skip C4D's save switch,
    so switch them off in memory; stop with exit 5 if that fails. Returns a log line."""
    try:
        import redshift
    except ImportError:
        return "aov files: no redshift module, not checked"
    vp = doc.GetActiveRenderData().GetFirstVideoPost()
    while vp and vp.GetType() != RS_VIDEOPOST:
        vp = vp.GetNext()
    if not vp:
        return "aov files: no Redshift post"
    aovs = redshift.RendererGetAOVs(vp)
    writing = [a for a in aovs if a.GetParameter(c4d.REDSHIFT_AOV_FILE_ENABLED)]
    if not writing:
        return "aov files: none write files"
    for a in writing:
        a.SetParameter(c4d.REDSHIFT_AOV_FILE_ENABLED, False)
    redshift.RendererSetAOVs(vp, aovs)
    if any(a.GetParameter(c4d.REDSHIFT_AOV_FILE_ENABLED) for a in redshift.RendererGetAOVs(vp)):
        fail(5, "could not switch off AOV file output; a render would write outside OUT")
    return "aov files: %d AOV file output(s) switched off in memory" % len(writing)


def denoise_off(doc):
    """Switch Redshift's denoiser and post effects off in memory, so solo frames add up (neither is linear).
    Returns a log line."""
    rd = doc.GetActiveRenderData()
    vp = rd.GetFirstVideoPost()
    while vp and vp.GetType() != RS_VIDEOPOST:
        vp = vp.GetNext()
    if not vp:
        return "denoise: no Redshift post found, left as is"
    # Parameter IDs read from a C4D 2027 + Redshift build (live test, Nov 2026); constants vary between builds.
    vp[2006] = False                       # DENOISE_ENABLED
    vp[60008] = 0                          # the basic panel's Denoising switch
    pfx = vp[5401]
    vp[5401] = False                       # Post Effects (camera tone mapping, bloom...): not linear either
    return "denoise: off for solos (read back %s); post effects was %s, now %s" % (bool(vp[2006]), pfx, vp[5401])


def zero_light(doc):
    """Insert an enabled Redshift area light at zero intensity, so a frame with every scene light off gets no
    default light (trap 20). The caller removes it after the render."""
    z = c4d.BaseObject(RS_LIGHT_IDS[0])
    if z is None:
        return None
    z.SetName("Teardown zero light")
    try:
        z[c4d.REDSHIFT_LIGHT_PHYSICAL_INTENSITY] = 0.0
    except Exception:
        z[11004] = 0.0
    doc.InsertObject(z)
    return z


def view_camera(doc, template, ctr, hero_mg, yaw_deg, pitch_deg, dist, name):
    """A clone of `template` (no animation) placed `dist` from world point `ctr`, yaw/pitch measured around the
    hero's own axes from straight in front (hero faces -z), aimed at ctr, up = hero +y. Inserted and made active."""
    ax, ay, az = hero_mg.v1.GetNormalized(), hero_mg.v2.GetNormalized(), hero_mg.v3.GetNormalized()
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    dirv = (-az * math.cos(yaw) + ax * math.sin(yaw)) * math.cos(pitch) + ay * math.sin(pitch)
    pos = ctr + dirv * dist
    c = template.GetClone(c4d.COPYFLAGS_NO_ANIMATION) if template else c4d.BaseObject(c4d.Ocamera)
    c.SetName("Teardown " + name)
    z = (ctr - pos).GetNormalized()
    x = ay.Cross(z).GetNormalized()
    y = z.Cross(x)
    doc.InsertObject(c)
    c.SetMg(c4d.Matrix(pos, x, y, z))
    doc.GetRenderBaseDraw().SetSceneCamera(c)
    return c


def frame_distance(half_width, hfov_deg, margin=1.05):
    """Camera distance that fits +-half_width across the frame."""
    return half_width / math.tan(math.radians(hfov_deg) / 2.0) * margin


def setup_probe():
    """Shared start for the render probes: load SCENE, find HERO (exit 3 before any render if wrong), pick the
    camera and the frame (FRAME, else the most-square frame). Returns a dict."""
    scene = env("SCENE", required=True)
    hero_name = env("HERO", required=True)
    out = out_dir(scene)
    doc = load(scene)
    objs = list(walk(doc.GetFirstObject()))
    hero = find(objs, hero_name, "Hero")
    cn = env("CAMERA")
    cam = find(objs, cn, "Camera") if cn else render_camera(doc, objs)
    f0, f1, fps = frame_range(doc)
    fr = env("FRAME")
    if fr is not None:
        try:
            fr = int(fr)
        except ValueError:
            fail(2, "FRAME must be a whole frame number, got %r" % fr)
    elif cam is not None:
        rows = []
        for f in range(f0, f1 + 1):
            at(doc, f)
            _, c = hero_box(hero)
            ctr = hero.GetMg() * c4d.Vector(*c)
            rows.append({"f": f, "face_angle_deg": td_core.face_angle(tup(-hero.GetMg().v3), tup(cam.GetMg().off - ctr))})
        fr = td_core.most_square(rows)
    if fr is None:
        fr = f0
    at(doc, fr)
    box, c = hero_box(hero)
    if not box:
        fail(3, "hero '%s' has no geometry at frame %d" % (hero_name, fr))
    mg = hero.GetMg()
    sx, sy = mg.v1.GetLength(), mg.v2.GetLength()
    half = max((box[1][0] - box[0][0]) * sx, (box[1][1] - box[0][1]) * sy) / 2.0
    return {"doc": doc, "objs": objs, "hero": hero, "cam": cam, "frame": fr, "fps": fps, "out": out,
            "ctr": mg * c4d.Vector(*c), "mg": mg, "half": half, "scene": scene}
