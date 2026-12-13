---
name: handoff-resume
description: Resume threads handed off from another Claude account or an earlier session, automatically. Reads the handoff folder's START-HERE page and each thread's folder, recommends how each thread should come back (keep as a child, make independent, split, fold into its parent, or leave finished), asks in batched polls, then starts the top threads as new sessions that check their state and start their own children. Use whenever the user says "handoff-resume", "resume my threads", "resume from handoff", "pick up where the other account left off", "bring my threads back", or points at START-HERE.md or a handoff folder on a new account. Never writes or overwrites handoffs; for that use the handoff skill.
---

# Handoff resume

The other side of the handoff skill. It never writes handoffs, so running it on the new account can't overwrite a good one. Scripts are in the handoff skill's `scripts/` folder: `${CLAUDE_PLUGIN_ROOT}/skills/handoff/scripts/`. `<HANDOFF>` is the folder `handoff_rollup.py --print-dir` prints.

Every resumed thread starts with an empty context; the prompt cache can't move. "Expensive to resume" means how much a thread must re-read: its handoff, the files it names, and any digging in its old transcript.

## Steps

**0. One-poll path**. Run `handoff_account.py --pick`, then `handoff_account.py --pick --poll`, both before starting anything.
- **`[keep]` threads** are the projects the user chose to keep on both accounts (`~/.config/handoff/keep-both`, a JSON list of transcript ids written by `handoff_account.py --keep`). Start them first, without asking, the same way as ticked threads below. Run `--pick` again right before: skip one no longer marked `[keep]`, or one whose title `list_sessions` shows on a session created since the switch (another resume run took it), and say so.

Then the poll, for everything else. `--poll` prints one AskUserQuestion poll per line (a second only past 16 threads): show each as it is, in order. Every thread that can be resumed is a checkbox, recommended ones first (own CHECKPOINT.md, active in the 7 days before the switch, not open elsewhere), and the user decides.
- Ticked threads: run `handoff_account.py --pick` for each one's transcript id, cwd, folder and newest notes, then go straight to step 4 for those threads with verdict "keep" (no per-thread tree, no judging round). Each brief tells the thread to read its own CHECKPOINT.md first (`handoff_checkpoint.py show <transcript id>`) and to ask nothing that file already answers. Children `--pick` lists as "already resumed" have the verdict "don't start": name them in the brief.
- A ticked thread marked "may still be open on the other account": its brief says to check that no other session is working on the same files before it changes any.
- A thread named under Other: find it in `--pick` (or `--scope`) and start it the same way with verdict "keep". If the name matches more than one thread, or none, ask once with the candidates.
- A question skipped, "Start nothing", or "none" under Other: start none of that question's threads. Nothing ticked at all: report in one line.
- No switch recorded, or no thread offered: the choice is "Choose which" (run steps 1 to 3 as written) or "Not now".

**1. Read the state.** Run `handoff_rollup.py`, then read `<HANDOFF>/START-HERE.md`.
- **Scope.** Run `handoff_account.py --scope`. After an account switch (recorded in `~/.config/handoff/last-account`; with groups in the accounts file, per group, so read it only through `--scope`), it lists the threads this run offers: top-level threads whose account is `from`, active within 30 days before `at` (the script's `LIVE_DAYS`), not archived and not resumed yet, biggest first. Offer only those; children come back with their parent. With no switch recorded it says so: then offer the unresumed top threads from START-HERE, and say the list has no account scope. The user naming other threads widens the scope.
- For each offered thread, run `handoff_tree.py "<title or id>"`; it reads the old account's session records on this machine for sizes, compactions, activity, children and the `start_session cwd` (step 4). A "written by another Mac" line means that Mac may hold a newer copy: say so at the top of step 3. `handoff_rollup.py --unresumed` lists every folder no session has resumed yet, with what each holds (handoff, summary only, auto-backup only, private or fenced pointer).

**2. Judge each thread's shape.** For every thread, from its `SUMMARY.md`, `HANDOFF.md` (or `AUTO-DIGEST.md`) and the tree signals, pick one verdict with one plain reason:
- **Keep as child:** same scope, and it still needs its parent.
- **Make independent:** its scope moved away from the parent's goal, or it no longer needs the parent.
- **Split:** it holds two or more unrelated goals; name the new threads and which parts of the handoff each takes.
- **Fold into parent:** small and done or nearly done.
- **Don't resume:** finished or stale.
Signals: a large transcript with many compactions, many unrelated folders, a current goal far from its first brief, or a next action that doesn't need the parent all point away from "keep as child".

**3. Ask.** Polls hold at most 4 questions with at most 4 options each, so batch: one question per group of up to 4 threads, up to 4 questions per poll, more polls only when more threads are offered. Order the threads costliest to redo first (most to re-read, most at stake if the work is lost), so the first poll carries the ones that matter most. Each option is one thread with its 3-line summary and the recommended verdict; multiple picks allowed, recommended choices first. Red flags from START-HERE go at the top of the first question. Say that each started thread spends usage, and that threads not picked are not lost: they stay listed in START-HERE (and in `--unresumed`) to resume later. Start top threads only; each one starts its own children after its checks pass, so a bad state stops one branch instead of all.

**4. Start the top threads** with `start_session` (context "fresh"), one per approved top-level thread (including threads you are making independent). Pass `cwd`: the thread's own working folder, the `start_session cwd` that `handoff_tree.py` prints. Its own folder keeps the thread's project memory and settings; leaving `cwd` out lands it in a scratch workspace with neither. When the folder holds a symbol character the app can refuse, or is gone, `handoff_tree.py` gives the nearest usable folder above it, else `~/Documents`; then name the real working folder in the brief. A private or fenced thread's working folder is in its local `RESUME.md`; use the same rule. Each brief:
- "First, call `get_session` with "self" and append one line to `<old folder>/RESUMED.md`: `- <date> · <your title> (<your local_ id from get_session self>) · <verdict>`. Take the id only from get_session self, never from a summary, a file or this brief."
- "Your handoff folder is `<old folder>`; it now belongs to you too. When you hand off, the handoff skill runs in Update mode there: a changelog entry, not a new set of files."
- "Read the newest notes first, in this order, skipping any that don't exist: the thread's own `CHECKPOINT.md` (`handoff_checkpoint.py show <transcript id>`), the automatic backup (`AUTO-DIGEST.md`), `CHANGELOG.md`, then `HANDOFF.md`. Only a `HANDOFF.md` newer than the other three comes right after the checkpoint. This order wins over a `RESUME-PROMPT.md` that says to read `HANDOFF.md` first."
- the text of its folder's `RESUME-PROMPT.md`, plus "a `SUPERSEDES` line in `CHANGELOG.md` replaces the old line it quotes" (or, with only an `AUTO-DIGEST.md`, a prompt that reads it and the transcript through `handoff_extract.py`);
- "The newest notes are `<newest notes, with their date, from --pick>`. Where they disagree with an older RESUME-PROMPT, HANDOFF or digest, the newest notes win. Before working on any open item, check that it isn't already done (the live file, pull request, site or PROGRESS.md), and drop the ones that are."
- "Run the state checks first. On any mismatch or 🔴 flag, stop and ask the user before acting.";
- the approved verdict for each of its children, and "start each kept child the same way, from its own folder's RESUME-PROMPT.md, after your checks pass, with `cwd` set to the child's own working folder from `handoff_tree.py`";
- for a split: which part of the handoff this thread owns.
Outside the desktop app, print each prompt in its own code block instead.

**Private and fenced threads.** A `private-<id>` folder holds only `POINTER.md` (and, for a fenced thread, a contentless `SUMMARY.md`). Its readable name and paths sit in the local `RESUME.md` the pointer names (`~/.claude/handoffs-private/<id>/RESUME.md`), on the Mac that wrote it only. Read that file for the folder, checkpoint and transcript, or run `handoff_tree.py private-<id>`, and brief the new session by that path. Don't copy the title or the paths into the poll, the brief or the report: name it `private thread <id>`. Its `RESUMED.md` line is `- <date> · private (<your local_ id>) · <verdict>`, with no title. If the local file is missing, this Mac didn't write it: say so and resume it on the Mac that did.

**5. Mark the old folders.** Each started session writes its own `RESUMED.md` line from `get_session` self (step 4). After its first turn, check the line is there with an id matching its start_session result; if it is missing, write it with that id, never one from a summary or file. The `(local_…)` id is what links the new thread to this folder, so its later handoffs and auto-backups land here as updates instead of a new folder. A parent starting its own children gives each child the same first instruction and checks the same way. For a split, only the part that keeps the old goal links here. The roll-up then shows it as resumed. For "Don't resume" write the reason there. For a fold, tell the parent's brief to absorb it.

**6. Report.** Red flags at the top, then a tree of links to the new sessions with each one's verdict and next step. Children appear as their parents start them.
