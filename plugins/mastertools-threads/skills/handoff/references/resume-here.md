# Resume here: the shape of section 4

Section 4 of `HANDOFF.md`, and the thread's own section of an in-project checkpoint (`PROGRESS.md`), use this block. A cold reader runs it on paper: every line below is something the next session needs before its first command. A blank line is a finding; "none" is a fine answer.

```
## Resume here (<YYYY-MM-DD HH:MM from `date`>)
Who: <this thread's ids (transcript, local_), parent, who it reports to and how>
Files: <the files the next action reads and writes, absolute paths>
State, live-checked <time>: <what is running, open, saved; each line from a tool run at that time>
Step 1, preconditions: <holds and who lifts them; how to ask; messages sent but not confirmed read>
Steps, in order:
  1. <command or edit> · How: <files and lines it touches> · Owner: <thread> · Tell first: <peers or none>
     Makes: <output> · Bar: <number and its source, or "no bar yet: run <baseline step> first">
     On failure: <first failure: one retry in a new process> · <second: stop and report to <who>> · Safe to re-run: <tested how, or untested>
  2. …
Gates: <hooks, review gates, QC gates or permission rules that can block a step, and what clears each>
Last real run: <the newest output of each kind section 4 makes, and the script, log and inputs that made it>
Designed vs not yet designed: <what is settled, with the known facts; what still needs design>
Never: <every "never" rule word for word from its source, or "retired by <who>, <date>">
Overrides: <project-log lines that read as live but are now false, quoted, each marked [old] in the log>
Loose ends: <small things owed>
Deliver and report: <what the user receives and in what form> · <who else is told: lanes freed, coordinators> ·
  <the route that works from a new account: shared notes folder, CHANGELOG; send_message ids don't carry>
```

Rules for the block:
- Walk every step to the definition of done, not only the first three. Each step names its output, its bar, what to do on a first and a second failure, and who is told.
- Each check states its bar with the source (rule, kit section, ruling), or says "no bar yet" and names the baseline step that sets one and runs first.
- With no project rule, a step that fails gets one retry in a new process, then the thread stops and reports.
- The last real run is traced from disk: the newest output, the script or log beside it, and the inputs it used. Never a script remembered as the right one.
- An idea of Claude's in a step is marked "proposed, not ruled".
- Superseded lines stay as history, marked `[old]`, so `handoff_lint.py --checkpoint` skips them.
- Times, pids, app state and media facts (size, fps, frame count, length) come from a tool read at write time (`date`, `ps -p`, `sips`, `ffprobe`), written with the probe time.
