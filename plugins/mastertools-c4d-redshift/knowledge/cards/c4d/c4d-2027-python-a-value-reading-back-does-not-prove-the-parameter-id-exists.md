---
id: c4d-2027-python-a-value-reading-back-does-not-prove-the-parameter-id-exists
title: A parameter id that reads back its value can still be bogus: check it against GetDescription() or the visible effect
domain: c4d
tags: [parameter ids, description, verification, silent failure, scatter, c4dpy, python, scripted scene, live test]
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
Live-test finding. Writing an id the object does not have (for example `op[1000] = 1` on the 2027 MoGraph Scatter object, where 1000 is not in its description) raised nothing and read back 1. The value only sits in the object's container; the scene does not change. This is the main way a scripted scene fails silently on a guessed or outdated id.
Related, same tests: probing a missing plugin object with `c4d.BaseObject(id)` raised `BaseException` ("plugin ... is missing"), which an `except Exception` guard does not catch.

**Use it:** confirm every id against `obj.GetDescription(c4d.DESCFLAGS_DESC_NONE)` or against a measured effect (clone count, bounding box, a render). Wrap object-id probes in `except BaseException`.
