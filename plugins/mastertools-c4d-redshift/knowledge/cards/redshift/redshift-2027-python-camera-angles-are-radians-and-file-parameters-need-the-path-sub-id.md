---
id: redshift-2027-python-camera-angles-are-radians-and-file-parameters-need-the-path-sub-id
title: Redshift by code: camera angles are radians, focus target overrides focus distance, and file parameters need the REDSHIFT_FILE_PATH sub-id
domain: redshift
tags: [redshift camera, shutter angle, radians, focus, dome light, texture path, parameters, c4dpy, python, scripted scene, live test]
applies_to: Cinema 4D 2027 + Redshift, Python (c4dpy), tested 2026-12-09
status: V
confidence: medium
decay: medium
read: 2026-12-13
recheck_by: 2027-12-09
sources: [src:c4dpy-live-tests]
feeds: []
conflicts: none
---
Live-test findings.
- The Redshift camera's shutter angle (`RSCAMERAOBJECT_SHUTTER_ANGLE`, 1212) reads 3.14159 by default: it is in radians. Writing 180.0 meant 180 radians and smeared the frame. The aperture angle (1302) is likely the same; not tested.
- The camera's focus target (1130) overrides the focus distance (1010), so a rack focus is keyed on the target null.
- For projection maths, the effective sensor width is `RSCAMERAOBJECT_APERTURE` (1006), which folds in the fit mode; reading the sensor-size x value gave the wrong width in crop and vertical fit.
- Redshift file parameters (such as a dome light's texture) refused a plain string (TypeError), and a plain read raised "Parameter value not accessible". Writing and reading through the sub-id worked: `L[c4d.REDSHIFT_LIGHT_DOME_TEX0, c4d.REDSHIFT_FILE_PATH] = path`.

**Use it:** write angles with `math.radians(...)`, rack focus with a target null, take sensor width from 1006, and address Redshift file parameters through `REDSHIFT_FILE_PATH` (sibling sub-ids exist for colour space and layer). Read every value back.
