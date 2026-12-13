---
id: c4d-2027-python-code-made-voronoi-fracture-is-one-piece
title: A Voronoi Fracture made by code gives one piece: the piece count lives on its point source
domain: c4d
tags: [voronoi fracture, shatter, point source, mograph, msg_menuprepare, c4dpy, python, scripted scene, live test]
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
Live-test finding. A Voronoi Fracture created by code produced a single piece, and setting its own point-amount and point-input parameters changed nothing. The count lives on the point source inside the fracture's sources list.
Sending `MSG_MENUPREPARE` to the new fracture added the default distribution source, the same one the menu command adds.

**Use it:** send `MSG_MENUPREPARE`, then get the source with `ID_FRACTURE_INPUT_POINTS` and `ObjectFromIndex(doc, 0)` and set `ID_POINTCREATOR_CREATEDPOINTAMOUNT` (6007) on it. Count the pieces to verify.
