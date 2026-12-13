---
id: c4d-2027-c4dpy-mograph-cache-bake-sequence-silently-bakes-nothing
title: MoGraph Cache 'bake sequence' does nothing headless: the button call succeeds and the cache stays empty
domain: c4d
tags: [mograph cache, bake, headless, cache tag, silent failure, c4dpy, python, scripted scene, live test]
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
Live-test finding. In c4dpy, pressing the MoGraph Cache tag's bake-sequence button by code returned normally (`CallButton` gave None, `Message` gave True) and wrote 0 bytes. The sequence bake appears to rely on the interactive bake window, which a headless session does not have.
What worked: step the frames yourself (`doc.SetTime` + `doc.ExecutePasses` per frame) and press the bake-frame button (`MGCACHETAG_BAKEFRAME`) on each one.

**Use it:** bake frame by frame in c4dpy, then gate on the tag's memory-used readout being above zero. A successful call is not proof of a bake.
