---
id: comp-ae-extractor-channel-by-script-via-saved-preset
title: EXtractoR's channel can't be set by ExtendScript, but a preset saved once per pass and applied with layer.applyPreset sets it exactly, and the pick survives replaceSource
domain: comp
tags: [extractor, exr, multichannel, extendscript, applypreset, ffx, animation preset, replacesource, after effects, aov, script, template]
applies_to: After Effects 27.0 (27.0x78) and After Effects (Beta) 27.1 (27.1x63), EXtractoR as bundled
status: V
confidence: medium
decay: medium
read: 2026-12-08
recheck_by: 2027-06-08
sources: [src:ae-live-tests, https://community.adobe.com/t5/after-effects-discussions/how-to-control-extractor-using-script/m-p/9246363]
feeds: [after-effects-engineering]
conflicts: none
---
Measured in After Effects 27.0 and the 27.1 Beta. EXtractoR's channel field ("Channel Info", matchName EXtractoR-0013) is a custom value: a script can neither read nor set it. Black Point, White Point and UnMult are ordinary and scriptable. None of five likely names for a native "layers from EXR channels" command exist as menu commands.

The workaround works. Pick the pass by hand once, save the effect as an animation preset (.ffx), then select a layer and call `layer.applyPreset(File)`. A layer set this way rendered pixel-identical to the hand-set layer. After `layer.replaceSource(otherExr, false)` the effect kept its pick and read the same pass from the new file. A preset saved in the 27.1 Beta worked unchanged in 27.0, and both versions rendered pixel-identical frames. That gives two scripted routes: one .ffx per pass, or a template comp of hand-set layers whose sources are swapped per job.

Test: a 10-channel half-float EXR with constant known values per pass (beauty 0.5; diffuse 0.1/0.2/0.3; a second file with diffuse 0.4/0.5/0.6). Output frames scaled exactly with the diffuse values in both files. Absolute output levels were not checked: the PNG export applied its own scale.

Related: `comp-ae-multilayer-exr-extractor-setup-and-fixes` covers the hand setup (frame rate, linear working space, one EXtractoR per pass). This card covers setting the pass from a script.

**Use it:** our own test, one pass (diffuse), two After Effects builds. A community forum thread (read 2026-12-13) says custom effect panels are not exposed to scripts and suggests the same preset route. Ship the .ffx files with the tool, since presets live in each user's folder. Channel names must match between files.
