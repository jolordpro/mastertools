# Running scripts in After Effects

`aerun.py` is the one default way to run any `.jsx` in AE, from any project. Call it from the scripts folder named in
SKILL.md (`<scripts>` below). Never copy it into a project: a copy drifts from the frozen one and stops getting fixes. Its header
names the source sha (a29cd534), the QC freeze (FREEZE_render v2 b941ea8aa0c04258) and the only changes made for the skill.

```
python3 -I "<scripts>/aerun.py" --app 2026|2027|beta <tool.jsx> [KEY=VALUE ...] [--lane A] [--timeout SEC]
python3 -I "<scripts>/aerun.py" --app 2026|2027|beta --running   exit 0 runs, 5 not running (sends nothing)
python3 -I "<scripts>/aerun.py" --app 2026|2027|beta --dialogs launch  G3 scan only: 0 clean, 6 a dialog
python3 -I "<scripts>/aerun.py" --app 2027 --slot take|free|show   AE 2027's own slot (bare --slot is 2026's)
python3 -I "<scripts>/aerun.py" --gateinfo                        the qc_gate.py it will use, with its sha
```

Exit codes: 0 done, 1 script error / lint or gate refusal / no END line / osascript failed, 2 usage, 3 lock wait
ran out, 4 slot held by another lane, 5 AE not running, 6 a dialog (or breadcrumbs unreadable).

Settings, all optional except the ES3 lint:
- `AE_ES3LINT`: path to an `es3lint.sh` (else the one shipped next to aerun.py in this skill). It needs `node` on PATH (a launchd or cron PATH may lack it). Missing: every call is refused.
- `AE_QC_GATE`: used only when the skill's own `<scripts>/qc_gate.py` is missing.
- `AERUN_KITS="name=/abs/tools/dir;name2=/abs/dir2"` and `AERUN_KIT=name`: look a bare tool name up in a kit folder.
- `AE_LANE` (or `--lane`): the lane that owns the AE 2026 slot (`--slot take|free|show`) or the AE 2027 slot
  (`--app 2027 --slot take|free|show`). Each app keeps its own: `/tmp/ae_slot_2026`, `/tmp/ae_slot_2027`. The Beta has none.
- `AERUN_TEST=<dir>`: stubs only. Moves every file into `<dir>` and takes `pgrep`, `ps`, `osascript` from `<dir>/bin`.
  Tests: `tests/test_aerun.py` in this plugin's source repo.

## Hard rules (QC dialog-proofing ruling, Nov 1)

1. **Never launch AE from a script call.** aerun checks the exact app binary with `pgrep` first and asks "is running"
   inside the AppleScript. AE not running: exit 5, nothing sent. The user starts AE.
2. **Open projects in the background:** `open -g -a "<full app path>" file.aep`, never `open -a` alone.
3. **Never make an `.aep` read-only** (no `chmod 444`, no locked flag). AE answers a locked file with a modal
   ("File is locked") that swallows the next call. Guard every save in ES3:
   `if (dst.exists && dst.readonly) throw new Error("locked " + dst.fsName);`
4. **Scan for dialogs after every call.** aerun reads AE's Sentry breadcrumbs (the newest `SentryIO-db/*.run`,
   `__sentry-breadcrumb1` and `2`) for `Up_DlgShow` / `AEErrorDialog` entries, before the send and after it. A hit
   prints `DIALOG`, writes the stop flag and exits 6; every later call to that AE exits 6 until AE is relaunched.
   Stop on a hit: send nothing more, and tell the user what the dialog said. Unreadable breadcrumbs count as a hit.
5. **Exit 0 needs two things:** osascript's own rc 0, and a log whose last line starts `END`, written by `H.run`'s
   `finally`. Any `ERR ` line, a missing END or a missing log is exit 1, even when other lines are there.
- Re-pin `SENTRY` in aerun.py when AE or the Beta changes major version: a pinned folder for an old version stays readable, so the scan would report clean and miss real dialogs.
6. **Lint before send:** `<scripts>/ae_dialog_lint.py` on every `.jsx`, `.sh` and `.py` the job uses (alert/confirm/
   prompt, entry code outside `H.run`, `endSuppressDialogs` outside `finally`, `app.quit`, unguarded `.save(`,
   `open -a` without `-g`, `tell application` with no "is running" check, `chmod` read-only on an `.aep`). aerun then
   runs es3lint and `qc_gate.py` on the filled script itself. Never pass `--nogate`.
   ae_dialog_lint.py is a tool, not a job input: run on itself it flags rule S1 on its own message text. Leave it out of self-checks.
7. **Pick AE by its full app path, never the bundle id.** AE 2025, 2026 and 2027 share `com.adobe.AfterEffects.application`
   and the binary name `After Effects`, so an id or a bare name can reach the wrong AE. aerun targets
   `/Applications/Adobe After Effects 2026/...`, `/Applications/Adobe After Effects 2027/...` and the Beta by path.
   AE 2027 and the Beta are both version 27.0 but keep Sentry breadcrumbs in different folders
   (`After Effects/27.0` and `After Effects (Beta)/27.0`); aerun pins each to its own.
8. **No call within 10 s of AE's launch** (aerun waits out the rest).
- **Leave After Effects running after a build or render.** A relaunch after a quit or force quit can stop on a startup modal that loads before plugins, leaves no breadcrumb and blocks every script until a person clicks it. To free memory, close the project instead. If AE must restart, tell the user first so they're at the machine.
- **Lint the script after its placeholders are filled,** not only the template: a quoted value pasted into a string literal can turn into a syntax-error modal. Pass data through files, never inside string literals.

## Parallel work

- **Scripted builds: one slot per AE app.** AE 2026, AE 2027 and AE Beta can each run one scripted build at a time (one lock
  per app: `/tmp/ae_busy_2026.lock`, `/tmp/ae_busy_2027.lock`, `/tmp/ae_busy_beta.lock`). Two jobs on one AE wait on the lock; they do not run side by side.
- **Renders scale with `aerender` processes**, not with script calls. Book them through whatever
  owns render slots on your machines.
- AE has no headless script runner like `c4dpy`: every script call goes to a running AE with its UI up.
- A socket listener inside AE (a startup script that takes jobs over a port) is unproven here. Not recommended.

## Batch renders: prove every output, retry once, name the frame

Source: field failure reports from a production panel, AE 2026 (26.x), November 2026; not a controlled test.
The panel ran batch renders. The same comp stopped within a frame or two of one spot across ten reports, and
several runs ended with outputs that were missing or left over from an earlier run.

- **A render is done only when its file is.** After each render-queue item, check the output: it exists, its
  modified time is later than this run's start (an old file with the right name is not a pass), its size is
  above zero and stays the same across two reads a second or two apart, and, where you can read it, its frame
  count or duration matches the comp's work area. Report "missing", "left from an earlier run" and "incomplete"
  as three separate results; don't fold them into one "failed".
- **Before the run, write a small progress file per item** (item, output path, start time, last frame reached).
  If AE quits mid-render, the next launch can read it and say which item stopped and where.
- **If AE quits mid-render, retry that item once**, after AE is back up and idle. Not more: a crash that repeats
  at the same frame is in the content, not bad luck.
- **Report the frame it stopped on**, as "stopped at frame 61 of 480 (After Effects quit mid-render)", plus
  "tried twice" when the retry also failed. When two tries stop within a few frames of each other, say so and
  point at what starts near that frame (a layer's in-point, an effect, a footage item, a precomp). That is the
  lead for the fix.
- Keep going with the other items after a failure, then list every failed item together at the end, each with
  its own reason.

## Panels that load their interface from a shared place: check the engine first

Source: field failure reports from a production panel, AE 2026 (26.x), November 2026; not a controlled test.
The panel is a CEP panel whose UI loads from a shared folder. An interface update that needed a newer host engine
than the installed panel had was refused many times; other updates were refused because the page didn't start
within 10 s, or the new copy couldn't be moved into place.

- **Stamp both halves with a version.** The host engine (the `.jsx` side) carries an engine id; every interface
  build in the shared place declares the minimum engine it needs.
- **Check before you load.** The loader compares the two. If the interface needs a newer engine, it does not load
  it. It keeps (or falls back to) the **last interface that worked with this engine**, stored locally, and shows
  one plain line, for example: "Interface 1.6 needs a newer engine (this panel has an older one). Using 1.5.
  Update the panel to get 1.6." No dialog, no stack trace.
- **Treat a slow or broken load the same way:** if the new page doesn't report ready within a fixed time (10 s
  worked), or the copy into place fails, fall back to the last good build with a plain line saying why.
- **If the engine is missing or older but the panel ships the right one**, reload the panel's own host script
  once, check the engine id again, and only then load the interface.
- Record each refusal or fallback in the panel's log, with both version ids, so a support check can read why a
  user is on an older interface without asking them.
