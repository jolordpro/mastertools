---
id: c4d-2027-python-extrude-depth-is-extrusion-offset-and-cap-bevels-add-to-it
title: Scripted Extrude: depth is EXTRUSIONOFFSET (1009), not EXTRUDEOBJECT_MOVE, and Constrained cap bevels grow outside it
domain: c4d
tags: [extrude, bevel, caps, logo, depth, c4dpy, python, scripted scene, live test]
applies_to: Cinema 4D 2027 Python (c4dpy), tested 2026-12-08
status: V
confidence: medium
decay: medium
read: 2026-12-13
recheck_by: 2027-12-09
sources: [src:c4dpy-live-tests]
feeds: []
conflicts: none
---
Live-test finding. Setting `EXTRUDEOBJECT_MOVE` (1002) by code left a logo extrude at the default 100 cm depth while Direction was Auto; the depth that took effect was `EXTRUDEOBJECT_EXTRUSIONOFFSET` (1009).
Cap bevels in Constrained mode (the default) add to the offset instead of fitting inside it: the front face sat at the object's Z minus the start bevel, the back face at Z plus offset plus the end bevel. Different start and end bevels only held with Separate (3008) switched on; with it off, the end bevel copied the start.
Measured on a 20 x 20 rectangle extruded along +Z: Offset 5 with start bevel 0.5 and end bevel 0.25 (Separate on) gave Z -0.5 to 5.25 in Constrained mode, a depth of 5.75, and Z 0 to 5 in Extended mode. The width stayed 20. With Separate off, the same settings gave Z -0.5 to 5.5.

**Use it:** set depth on 1009, then either subtract the bevels from the offset or switch to Extended mode, where depth equals the offset. Place plates against the measured front face, not the object's position.
