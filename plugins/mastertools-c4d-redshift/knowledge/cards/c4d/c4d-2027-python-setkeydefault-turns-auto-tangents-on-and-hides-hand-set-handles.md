---
id: c4d-2027-python-setkeydefault-turns-auto-tangents-on-and-hides-hand-set-handles
title: SetKeyDefault switches auto tangents on, so handles set by code are ignored while still reading back as set
domain: c4d
tags: [keyframes, tangents, easing, handles, setkeydefault, animation curves, c4dpy, python, scripted scene, live test]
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
Live-test finding. After `CCurve.SetKeyDefault`, the key had `NBIT_CKEY_AUTO` (and remove-overshoot) on. With auto on, the curve ignored the handles written afterwards, yet `GetTimeRight` / `GetValueRight` still returned the written values, so a read-back check passed on a curve that did not move as designed.
In the same tests, `SetKeyDefault` on a link track (a Stage object's camera link key) cleared the key's object: the keys read back None and the Stage drove no camera until the object was written to the key again with `SetGeData` after the default call.

**Use it:** after `SetKeyDefault`, clear auto with `key.ChangeNBit(c4d.NBIT_CKEY_AUTO, c4d.NBITCONTROL_CLEAR)`, then set handles. Verify easing by sampling the curve over time, never by reading the handles back. On link tracks, write the object after the default call and read `GetGeData()` back.
