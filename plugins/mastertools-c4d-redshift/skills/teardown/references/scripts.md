# Teardown scripts: commands, arguments, outputs

`<td>` is this skill's scripts folder, `${CLAUDE_PLUGIN_ROOT}/skills/teardown/scripts`. `<out>` is a folder the
user keeps for this teardown, never the scene's own folder and never only a temp folder.
The c4dpy scripts take `KEY=VALUE` pairs after the script (or the same names in the environment; the
command line wins). Quote every path that holds spaces.

All c4dpy scripts load the scene into memory and never save it. Shared failure codes:
`2` bad or missing argument (including a missing `OUT`, or `OUT` set to the scene's own folder), `3` named
object not found (prints the closest names), `4` scene won't load, `5` a render would write outside `<out>`
(the probes switch off Redshift AOV file output in memory; 5 means that failed).

## teardown_readout.py (step 1, c4dpy, no render)

```
c4dpy "<td>/teardown_readout.py" SCENE=/abs/scene.c4d HERO="Logo" OUT=<out>/readout
```

| Argument | Meaning |
|---|---|
| `SCENE`, `HERO`, `OUT` | required. `HERO` takes a name or an `A > B` path |
| `CAMERA` | default: the render camera |
| `FRAME` | default: the frame where the hero is most square to camera |
| `PARTS` | comma list of section parts. Default: the hero's children (a child null is opened one level) |
| `MESH` | the baked body to measure. Default: the largest polygon object under the hero |
| `CUTS` | `y=23,y=-110,x=-10` in hero space. Default: three lines through the hero's box |
| `BASE` | the part whose front face is height 0. Default: the deepest part |
| `ONLY` | comma list of sections |
| `ELEVATE` | path to a folder holding elevate's `c4d_readout.py`, for its render and takes summary. Default: the elevate skill in this plugin (named skip if it isn't there) |

Output: `teardown_readout.json`, `teardown_log.txt`. Each section prints `ok`, `skip: <reason>` or `FAILED`.
Exit 5 if any section failed, after writing everything that did work. The motion section always runs when
`FRAME` isn't given, because it picks the frame.

## closeup.py (step 4, c4dpy, draft render)

```
c4dpy "<td>/closeup.py" SCENE=/abs/scene.c4d HERO="Logo" OUT=<out>/closeup MODE=clay
```

`MODE` beauty (the scene's materials, default) or clay (one clay material on every material tag, in memory).
`VIEWS` `yaw:pitch:name` list, default `0:0:front,40:15:orbit40,75:8:graze75`. `SIZE` square, 640 at most.
`CAMERA`, `FRAME`, `DROP_POSTS`. Output: `<mode>_<view>_f<frame>.png` and `.f32`, `closeup_<mode>.txt`.
Exit 6 if a render fails. Sampling stays as the scene has it.

## light_solo.py + solo_sum.py (step 5, c4dpy draft render, then python3)

```
c4dpy "<td>/light_solo.py" SCENE=/abs/scene.c4d HERO="Logo" OUT=<out>/solos
python3 "<td>/solo_sum.py" <out>/solos
```

`VIEW` front (a close camera, default) or shot (the scene's camera). `LIGHTS` a subset to solo (the sum
won't match then; naming a light that is off stops with exit 3). Lights that are off stay off. Output:
`solo_<nn>_<name>`, `none`, `all` (`.png` + `.f32`), `light_solo.txt` with each light's linking list.
Denoise is off for these frames (it isn't linear), and the `none` frame keeps one zero-intensity light on,
so no default light fills it (trap 20).

`solo_sum.py` adds the solos, subtracts the every-light-off frame N − 1 times (trap 8) and compares with
`all`. `--tol` (default 0.05) bounds the frame-mean error; the median lit-pixel error must be within 3×.
Exit 0 pass, 1 fail, 2 bad input. Writes `solo_sum.json`. Draft noise differs between renders, so expect a
few percent; a missing light or a forgotten dark frame shows as a much bigger gap. When the `none` frame is
brighter than the dimmest solo, it prints a note naming trap 20. In a folder with `light_solo.txt`, it sums
only the solos that run listed, so old files from an earlier run in the same folder are ignored (and named).

## diagrams.py (steps 3 and 6, python3 + Pillow)

```
python3 "<td>/diagrams.py" sections <out>/readout/teardown_readout.json
python3 "<td>/diagrams.py" motion   <out>/readout/teardown_readout.json --marks "15:glint starts,20:keys land"
python3 "<td>/diagrams.py" lights   <out>/readout/teardown_readout.json
```

| Board | Check that can fail |
|---|---|
| `depth_sections.png` | the parts the board draws tallest and deepest, and every part's range, equal the readout's |
| `motion_curves.png` | the board's frames equal the scene's frame range |
| `light_rig.png` | every enabled light is drawn (domes are listed) |

Exit 0 pass, 1 check failed, 2 bad input. Needs Pillow (`pip install pillow`); run it with the `python3`
that has Pillow installed (`python3 -I` hides a user-installed Pillow).

## Shared modules

- `td_core.py`: plain-python maths (sections, energy, angles, screen width, solo sums, F32 files). Tested
  without C4D in the plugin's `tests/test_teardown.py`.
- `td_c4d.py`: c4dpy helpers (argument intake, load, find with name suggestions, caches, edge sampling, probe
  cameras, draft render setup, the one-frame render that writes the PNG and the `.f32` floats).
