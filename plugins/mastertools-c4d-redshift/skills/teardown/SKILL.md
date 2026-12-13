---
name: teardown
description: Takes apart a finished Cinema 4D + Redshift scene the user admires and measures how it was built, so a new build can borrow its language. Runs a headless, read-only readout through c4dpy (generator settings with constant names, baked-mesh stats, depth sections, lights in the hero's own space, per-frame motion, material wiring, textures), then cheap draft probes (close cameras, one-light-at-a-time solos, depth and motion boards, profile matching) and writes a BREAKDOWN.md of measured, labelled recipes. Use when the user hands over a .c4d scene and says "tear it down", "break this down", "how did they build this", "learn from this build", "reverse-engineer this scene", or wants a measured reference build for a rebuild. Not for ranking polish ideas on a shot in progress (mastertools-c4d-redshift:elevate), defect or delivery checks (mastertools-plan-review:shakedown), render settings or Redshift values (mastertools-c4d-redshift:redshift), or building a new scene from scratch.
---

# Teardown

Teardown turns a good scene into numbers and recipes. It reads the file, renders a few cheap probes,
and writes down how the artist built it, with a label on every claim. It never changes or saves the scene.

## Laws

1. **Read-only.** Load the scene into memory, never save it, never write into the scene's folder (the scripts
   refuse an `OUT` folder that is the scene's own or inside it). Outputs go to a project folder the user keeps, never only
   to a temp folder the system clears.
2. **Measure, don't guess.** A tool named by guess is wrong until a measurement backs it (trap 2). Every number
   in the write-up carries a label (below).
3. **Cheap first.** The readout renders nothing. Probe renders come after it, at draft size only (640 pixels on
   the long side at most; the scripts refuse more). If the machine is busy with another render, finish the
   no-render steps first and come back.
4. **Every step ends on a check that can fail.** Name the check and its result in the write-up.
5. **The hero is an argument.** Name the hero object (and any part, camera or cut line) on the command line.
   No script may hard-code a scene's object names or paths.

## Labels

| Label | Meaning |
|---|---|
| M | Measured in this scene. True for this scene only |
| M+T | Measured, then reproduced in a test (state the gap) |
| V | A Maxon doc read in full on a stated date |
| P | Practitioner source |

A single-scene finding never becomes a rule. When the same pattern holds in a second scene, say so and
offer it to `mastertools-c4d-redshift:elevate` as a candidate move.

## Running the scripts

Scripts live in `${CLAUDE_PLUGIN_ROOT}/skills/teardown/scripts/`. Three of them run inside Cinema 4D's
command-line Python, `c4dpy` (it ships with Cinema 4D); the rest run in plain `python3`.

```
c4dpy "${CLAUDE_PLUGIN_ROOT}/skills/teardown/scripts/teardown_readout.py" SCENE=/abs/scene.c4d HERO="Logo" OUT=/abs/teardown/readout
```

- Arguments are `KEY=VALUE` pairs after the script, or the same names set in the environment.
- Not yet run inside c4dpy as of the 2026-12-13 release: the draft renders (`closeup.py`, `light_solo.py`,
  including the clay material) and passing `KEY=VALUE` on the command line. The readout logic and the
  plain-`python3` scripts are covered by tests. If arguments don't arrive, set the same names in the
  environment. If a draft render fails, report the c4dpy output and fall back to the readout alone.
- Use absolute paths for `SCENE` and `OUT`; quote any path with spaces.
- If c4dpy fails to start from the plugin folder (an unusual character in the path, trap 12), copy the
  `scripts/` folder to a plain path and run it from there.
- c4dpy has no time limit of its own. A readout of a heavy scene can take minutes; a probe render takes as
  long as the scene's own sampling at 640 pixels. Lower the scene's samples in a copy if probes run slow.

Load `mastertools-c4d-redshift:redshift` before step 1: any render value in the write-up is its call.

## Steps (cheap first)

| # | Step | Script | Check that can fail |
|---|---|---|---|
| 1 | **Readout.** Tags, generators with constant names, baked-mesh stats, depth sections, lights in the hero's space, light linking, keys and per-frame motion, render settings and AOVs, material wiring, textures | `teardown_readout.py` (c4dpy, no render) | Every section prints `ok` or a named skip. Read one known value back by hand (frame count, one light's energy) |
| 2 | **Decode, don't guess.** Map enum values to names from this C4D build (the readout's constant names); read duplicate-named parameters by ID | readout JSON | Each decoded value has its ID beside it |
| 3 | **Depth sections.** Height of every part along 3 cut lines through the hero | `diagrams.py sections` | The board's deepest and tallest parts match the readout's z ranges (the script checks and fails) |
| 4 | **Close cameras.** Front, 40° and 75° along the hero's own axes, beauty and clay | `closeup.py` (c4dpy, draft render, 640) | A wrong hero name stops before any render; every render reports `ok=True` |
| 5 | **Light solos.** One light on at a time, plus a no-light frame and the full render, at the close front camera | `light_solo.py` (c4dpy, draft render) then `solo_sum.py` | Solos add up to the full render within the stated tolerance |
| 6 | **Motion curves.** Hero face angle, screen size and camera distance per frame; mark the beats | `diagrams.py motion` | The board's frame range equals the scene's |
| 7 | **Reproduce the hard part.** Bracket a few generator settings, measure the same profile, keep the closest | pattern only: `references/profile-match.md` | A numeric gap against the reference, and one setting that should fail does fail |
| 8 | **Write it up.** `BREAKDOWN.md` (contract below) plus boards | | Every claim a reader must see has a board |

Commands, arguments and outputs for each script: `references/scripts.md`. Traps met so far: `references/traps.md`.
Read the traps before step 1.

### Draft renders (steps 4 and 5)

- 640 pixels on the long side at most. A teardown is a study, not a delivery: no full-size renders.
- Check the render log for a GPU-to-CPU fallback before comparing render times. Times from a CPU fallback
  are marked CPU in the write-up.
- The probes switch off image saving and Redshift AOV file output in memory, so nothing lands in the scene's
  own output folders (trap 15). Exit 5 means that switch failed and nothing was rendered.

## Output contract: BREAKDOWN.md

1. **Why it reads premium** (plain words, 5 to 7 points).
2. **Measured tables:** construction (part, height, built as, caps and bevels with constant names), materials
   (what drives each, the trick worth copying), lights (where from the hero, size, energy = intensity × 2^EV,
   what it does), camera and motion (beats), render and passes.
3. **Recipes** with labels (M, M+T, V, P), each one line, each with the number that makes it work.
4. **Corrections** to earlier notes.
5. **Not covered** (say so before anyone relies on it).
6. **Boards** table: every board's file and what it shows. Show the boards to the user as labelled images.

## Hand-offs

| Need | Skill |
|---|---|
| Rank polish ideas for a shot, or add a measured pattern as a candidate move | `mastertools-c4d-redshift:elevate` |
| Any render value, sampling, AOVs, colour management | `mastertools-c4d-redshift:redshift` (its ledger beats a readout) |
| Audit a finished render or delivery | `mastertools-plan-review:shakedown` |
| Fact lookups on C4D or Redshift behaviour | `mastertools-c4d-redshift:cg-knowledge` |

## Done means

The readout ran with every section ok or named, every probe render reported ok, the solos summed within
tolerance, the boards match the readout, and BREAKDOWN.md has labels on every number and a not-covered list.
