---
id: c4d-2027-python-primitives-made-by-code-get-no-phong-tag
title: Primitives created by code get no Phong tag, so smooth objects such as chrome render faceted
domain: c4d
tags: [phong, shading, primitives, chrome, faceting, c4dpy, python, scripted scene, live test]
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
Live-test finding. A primitive made with `c4d.BaseObject(...)` had no Phong tag (the interactive app adds one when you create the object from a menu). A chrome material on it rendered with visible facets.

**Use it:** after creating a primitive by code, add `obj.MakeTag(c4d.Tphong)` and set `PHONGTAG_PHONG_ANGLELIMIT` (1001) to True. A scene check can flag polygon objects with no Phong tag.
