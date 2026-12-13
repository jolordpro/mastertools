---
id: c4d-2027-c4dpy-new-simulation-headless-bake-keeps-only-the-start-state
title: Headless bake of the 2027 unified simulation (Rigid Body tag) stores only the start state, and matching renders don't prove a bake
domain: c4d
tags: [simulation, rigid body, bake, headless, cache, verification, c4dpy, python, scripted scene, live test]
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
Live-test finding. On scenes using the new Rigid Body tag (`Trigidbody`, 1059981), every headless bake route tried (the calculate-all button before or after stepping, the description-command message, or the button on every stepped frame) switched the cache mode on and added a few KB, but the cache held only the start state. Freshly loaded scenes rendered the bodies frozen mid-air, thousands of pixels from where a stepped run put them.
Unbaked scenes rendered correctly: c4dpy `RenderDocument` pre-rolled from frame 0 and matched a frame-by-frame stepped run.
Two identical renders proved nothing in these tests: unbaked pairs matched, an empty MoGraph bake matched, and a frozen start-state cache matched too.

**Use it:** don't bake new-simulation scenes in c4dpy; render them unbaked or bake in the interactive app. To prove any bake, fresh-load the scene, jump straight to a mid-motion frame, and compare it to a stepped run and to frame 0. Whether pre-roll covers the same case for Commandline renders was not tested.
