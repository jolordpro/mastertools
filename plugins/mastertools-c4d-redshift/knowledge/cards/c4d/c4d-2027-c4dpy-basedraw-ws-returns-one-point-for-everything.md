---
id: c4d-2027-c4dpy-basedraw-ws-returns-one-point-for-everything
title: Viewport projection (BaseDraw.WS) is meaningless in c4dpy: every point came back the same
domain: c4d
tags: [framing, basedraw, projection, safe area, headless, c4dpy, python, scripted scene, live test]
applies_to: Cinema 4D 2027 Python (c4dpy), tested 2026-12-09
status: V
confidence: medium
decay: medium
read: 2026-12-13
recheck_by: 2027-12-09
sources: [src:c4dpy-live-tests]
feeds: []
conflicts: none
---
Live-test finding. In c4dpy, `doc.GetRenderBaseDraw()` and `SetSceneCamera` ran without error, but `bd.WS(p)` returned the same vector, about (0, 0, -0.714), for every point tested. Any framing or safe-area check built on it passes or fails at random.

**Use it:** check framing headless from a render instead: render with alpha and measure the alpha bounding box, or project points yourself from the camera's matrix and lens values.
