---
id: c4d-2027-c4dpy-renderdocument-skips-the-view-transform-and-ignores-current-frame
title: c4dpy RenderDocument stills skip the OCIO view transform, can save an extra file, and render the whole range unless set to the current frame
domain: c4d
tags: [renderdocument, ocio, view transform, proof stills, commandline, colour, c4dpy, python, scripted scene, live test]
applies_to: Cinema 4D 2027 Python (c4dpy) and Commandline, tested 2026-12-09
status: V
confidence: medium
decay: medium
read: 2026-12-13
recheck_by: 2027-12-09
sources: [src:c4dpy-live-tests]
feeds: []
conflicts: none
---
Live-test findings. The same take rendered through c4dpy `RenderDocument` and through the Commandline renderer gave different colours on a flat blue swatch (about (18, 29, 119) against (20, 69, 144)): `RenderDocument` left out the view transform. With the render setting's save-image option on, it also wrote its own file to the tokenised output path, with no frame number in the name.
It renders whatever the frame-sequence setting says, so a scene set to all frames rendered the whole range for one "still".
Separately, the 2027 default view transform shifted flat brand colours on render; setting the document's view transform to "Un-tone-mapped" (picked by its cycle name, not a fixed index) made swatches match their hex values.

**Use it:** make proof stills with the Commandline renderer per take, or switch save-image off and treat `RenderDocument` colours as not final. Before any proof still, set `rd[c4d.RDATA_FRAMESEQUENCE] = c4d.RDATA_FRAMESEQUENCE_CURRENTFRAME` and the document time. For exact flat colours, check the view transform first.
