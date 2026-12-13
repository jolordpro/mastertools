---
name: handoff
description: Make Claude Code threads resumable from files alone, so the work can continue on another Claude account, in a fresh session, or after a long break. Writes one folder per thread (named by thread title, child threads nested inside their parent's folder) with a handoff, a short summary and a resume prompt; checks for live work the switch could lose (renders or servers started from a session, busy terminals, unsaved documents, uncommitted git work); asks once before waking child threads so they hand off too; and rolls everything up into one START-HERE page with red flags first. Use whenever the user says "handoff", "/handoff", "I'm switching accounts", "back up my threads", "make this resumable", "write a pickup file", "roll up the handoffs", or asks how to carry context or compacted context to another account. To resume on the new account, use the handoff-resume skill instead. Not for summarizing a thread for a person to read, and not for moving a session to the cloud.
---

# Handoff

A new account can't see this conversation, its prompt cache, or anything the old account owns: artifacts, scheduled tasks, cloud routines, the desktop session list. On the same machine it can read every file on disk: each thread's raw transcript (`~/.claude/projects/<folder>/<transcript id>.jsonl`, compaction summaries included) and the desktop app's session records of every account. So a handoff is a folder of files that point into what's on disk.

The prompt cache cannot move. It lives on the provider's servers, belongs to one account and expires within an hour. Every resumed thread starts with an empty context; say so if asked.

Between handoffs, write decisions, plans, tests and reasoning into the repo or project docs as the work happens, so a new session or another AI can pick up from files alone.

## Pick the mode

| The user says | Mode |
|---|---|
| handoff, switching accounts, back up this thread | **Write**, or **Update** when the folder already holds a handoff (then cascades to child threads after asking) |
| switching back, done on this account, update the handoff | **Update** |
| handoff here only | **Write**, no cascade |
| a message from a parent thread asking for a handoff | **Write as a child** (see step 8) |
| roll up, refresh START-HERE, what's left across threads | **Roll-up** |
| merge duplicate folders | **Setup** (merge) |
| turn on auto-backup, fence a project, usage alert | **Setup** |
| resume, pick up, points at START-HERE or a handoff folder | use the **handoff-resume** skill |

Scripts live in `${CLAUDE_PLUGIN_ROOT}/skills/handoff/scripts/`. Run each with `python3 -I`. `<HANDOFF>` below means the folder printed by `handoff_rollup.py --print-dir` (`$HANDOFF_DIR`, else the path in `~/.config/handoff/dir`, else `~/.claude/handoffs`).

## What a thread's folder holds

`<HANDOFF>/<Thread title>/`, with a child's folder inside its parent's. A hidden `.thread-id` file holds the transcript id; scripts find folders by that id, so a renamed thread keeps its folder. A thread resumed on another account shares the old folder: its id is added on the next line of `.thread-id`, found through the `(local_…)` id that handoff-resume writes into the old folder's `RESUMED.md`. One project keeps one folder, whichever account works on it.

| File | Made by | What it is |
|---|---|---|
| `HANDOFF.md` | Write mode | The full handoff. Transfer check at the top |
| `SUMMARY.md` | Write mode | 5 lines: stopped, next, waiting on the user, red flags, folder. Parents read this, because only about 400 characters of a child's report reach them |
| `RESUME-PROMPT.md` | Write mode | Paste-ready prompt, for places without the handoff-resume skill |
| `CHANGELOG.md` | Update mode | One dated entry per later handoff, from either account: what changed since the last one. Newest at the bottom |
| `CHANGELOG-ARCHIVE.md` | Update mode | Entries already folded into `HANDOFF.md` |
| `AUTO-DIGEST.md` | auto-backup hook | Script-made backup after each turn (no model, no usage). In a shared folder, other sessions write `AUTO-DIGEST-<id>.md`, so accounts never overwrite each other |
| `POINTER.md` | fence | No title, no fence word, no path: the thread's id and where its local `RESUME.md` sits (`~/.claude/handoffs-private/<id>/RESUME.md`), which holds the name and the paths in resume order: the project's checkpoint, the full handoff, then the transcript and the digest command |
| `files/` | Write mode | Copies of scratchpad files the next thread needs |

## Write mode

Don't start new work.

**0. Pause cleanly.** Finish or back out the current step so nothing is half-applied.

**1. Find yourself.** Your transcript id is the folder name in your scratchpad path. Run `handoff_tree.py <transcript id> --create`: it prints your title, parent, children (the whole subtree, with size, compactions and last activity) and creates your folder. Each thread line ends with `mode: WRITE` or `mode: UPDATE`. On UPDATE, switch to **Update mode** below now. If you were started outside the desktop app it finds no record: use `<HANDOFF>/<short title of your own>/` and write your transcript id into `.thread-id` there. A private or fenced thread's shared folder is named `private-<first 8 characters of the transcript id>`, never by title.

**2. Fence check.** If `handoff_tree.py` marks you PRIVATE or FENCED, read the local `RESUME.md` it names (`~/.claude/handoffs-private/<id>/RESUME.md`) for where to write. Inside a project, only the folder a `handoff_path:` line names is used, and only when it passes the checks: never an app workspace, never under a site root and never a folder a build or deploy file publishes. A 🔴 means it refused that folder (false alarms included; the check fails closed): pick another folder for the `handoff_path:` line (Setup). With no line, or a refused one, the full handoff goes to the fallback outside the project, `~/.claude/handoffs-private/<id>/`, on this Mac only and not synced. Do every step below into that folder, checks and cold read included; Update mode works there too. `<HANDOFF>` gets only `POINTER.md`. Never print or copy the title, the fence word or those paths into `<HANDOFF>`, a message or a summary. FENCED (regulated: client, patient or other confidential records) adds a `SUMMARY.md` in `<HANDOFF>` with no content details and an honest red-flag count ("Red flags: 2, in the project"), never a 🟢 the checks didn't earn. No content leaves the project except into that local fallback.

**3. Live check.** Run `handoff_live.py --thread <transcript id> --paths <folders you worked in> --scratch <your scratchpad>` (add `--no-git <folder>` where a project rule forbids git). It also lists memory files, app workspaces, allow-lists and armed job markers. If the project keeps a checkpoint, run `handoff_lint.py --checkpoint <PROGRESS.md> --section "<words from your section's heading>"` (with no heading or line naming them it reads the Resume here block or `## Now`, unless that holds several threads) and rewrite or mark `[old]` each 🔴 line; check each 🟠 live. In the desktop app also: `list_terminal_tabs` (a tab with `is_running_command: true` is a busy terminal in this session), your own background shells, scheduled tasks and artifacts you made. For each 🔴 that is yours: finish it, save it, or relaunch it detached (`nohup … &` or from the app) if it is safe and quick; otherwise record it. Never commit, push or close someone else's work to clear a flag; record it.

**4. Harvest.**
1. Your current context.
2. `handoff_extract.py <transcript id> --out <scratchpad>/digest.md` (never read a transcript whole). Only `[USER]` lines are the user's words; `FROM SESSION` and `BRIEF` lines came from other sessions. For older detail add `--summaries 4`. If `AUTO-DIGEST.md` exists in your folder, read its live check too.
3. Update state files you own first: your own CHECKPOINT.md (`handoff_checkpoint.py path <transcript id>` names it), then PROGRESS.md, COORDINATOR.md and notes. AUTO-DIGEST opens with a "Where it stands" block from your CHECKPOINT.md. Files another thread owns: note what they miss.
4. Copy anything the next thread needs from a scratchpad or the app's support folder into `files/`. If it's gone, say where its content went. Test fixtures, probe projects or inputs that live in `/tmp` or a scratchpad (macOS clears both) get a rebuild script in `files/` (`rebuild-<name>.sh`), and section 8 names it.
5. Copy all scripts into the `<HANDOFF>` root, next to `INDEX.md` (never into a thread folder), if they're missing or older there.
6. Run `date`. After any compaction, check every relative day ("tomorrow", "Friday") against it and write dates.
7. List each allow-list entry the live check marks 🟠 (publishes, sends, spends or deletes) in section 1.
8. Harvest standing rules and tool or connector ids from project files and compaction summaries into a "Standing rules" list in section 5. How to write to the user comes first. Copy every "never" rule word for word from its source (the brief, the project CLAUDE.md, helper briefs); each is listed or named as retired, with who retired it. A one-line "Rules:" summary doesn't count.
9. Re-check every carried "waiting on", open decision and 🔴 live before you write it: `gh pr view`, grep the project's rulings and decision logs where they exist. An answered item moves to section 5 with the quote and its source. Sweep for newer rulings back to the date each deliverable began, not only the digest window: grep the project's decision files for every id in the lists the thread used. A dated ruling or plan step still ahead gets ⏰.
10. **Owed by rule.** Deliverables a standing rule makes due at handoff time go in section 4, each done, owed (🔴) or waived by the user.
11. **Shared docs.** For each doc the digest lists under "Shared docs written through connectors", re-read it and record what changed since this thread's own last write.
12. **Quotes.** A quote of the user must match a `[USER]` line (`handoff_extract.py --user-only` lists them with line numbers). Otherwise write "relayed by <thread>".

**5. Write the files.** `HANDOFF.md` sections, in order:
1. **Transfer check.** 🔴 lines first: anything not transferred or off (live work from step 3, lost scratchpad files, unreachable children, missing paths). Then ⚪ expected items (prompt cache, artifacts to re-publish, scheduled tasks to re-create). Goal: no red.
2. Resume prompt (same text as `RESUME-PROMPT.md`).
3. Goal, mode (explore or ship), definition of done. Each done criterion names the build or route it applies to; when the current build differs, say so and ask in section 6 which criteria apply.
4. **Resume here**, in the shape `references/resume-here.md` gives: who, files, live-checked state, preconditions, every step to done (with how, owner, tell first, bar, failure branch, safe to re-run), gates, the last real run, never-list, overridden log lines, deliver and report. Quote the done criteria from their source (plan, brief, ruling) with a quoted phrase; never paraphrase them. A run that was interrupted (crash, compaction, usage limit) is PARTIAL, never pass: say how far it got, what its output proves and doesn't, and the exact command that resumes it.
5. Decisions, dated, in three lists kept apart: what the user said (quoted), what sessions or Claude decided, and proposals, each labelled "proposed, not ruled".
6. Open decisions, in three groups: open for the user, owned by another thread ("asked elsewhere: <thread>"), tabled. Each item passes three checks first: not already answered (the project's decision log, the owning thread's files), each choice can be carried out, and this thread owns the poll. An answered item that can be carried out moves to section 4 as this thread's work. A standing rule the work didn't follow becomes a question here. Diff the list against the project's own open-decision lists (DECISIONS, later-list, RULINGS): each item there is here, answered in section 5, or named as dropped.
7. Glossary of every label, id or shorthand a newcomer wouldn't know.
8. State on disk: files, repos, branches, uncommitted changes, backups, renders and builds with their output folders. Also the drop folders where deliveries land (with each delivery's format beside the target's: fps, size, codec), hand edits the user made since the last build (from a read-only diff, else "changes unknown"), every record file with its role and "current" or "stale", the next free id in each append-only log, and a re-check recipe: the commands that prove this state. Take git and deploy state from tools, not memory: `git status --short` and `git log -1` per repo (the live check prints both), and `handoff_live.py --deployed <source> <installed copy>` for anything said to be installed, deployed or live (it skips .git, __pycache__, node_modules, .DS_Store and .pyc, and says so).
   **Asset map**, for every deliverable the thread touches: where each version lives (tool, file, comp or folder), which one the current cut or build uses, and the user's past rulings on how it is built, quoted with date. Give each piece one id used in every file, or say which file's ids you mean.
9. Account-bound items, each marked "works from any account" or "re-create on new account": artifacts, scheduled tasks, peer session ids (check messaging from the new account; name a fallback route), connectors to reconnect, plugins to install.
10. Gotchas and denials: what failed, what was ruled out, actions a permission check refused.
11. Verified vs. unverified.
12. Related threads with transcript ids and folders: parent, peers, children (each "pending" until it reports, or "covered by its auto-backup" if you won't wake it). Then **Who must know**, one check in every mode, fenced included: for each thread whose work this one changed, the last message sent (date, gist), facts it hasn't been told, its open polls on the same work, and the message sent or owed. A message that came back "queued" or unconfirmed is ⚪ in section 1. "Requests out: none" only when nothing is untold.
13. Sources: transcript path and id, number of compactions.

Rules:
- Quote holds, rulings and "never" lines verbatim from their source. Never from a compaction summary. In files that grow (PROGRESS, CHANGELOG, ledgers) cite a heading or a quoted phrase, never a bare line number.
- 🔴 only for an action due before the next step. Context is ⚪. A deadline gets ⏰ and its date. Sort next actions by nearest deadline.
- Each script step you name records "done (date)" and "safe to re-run?". A step unsafe to re-run is 🔴 "never re-run". "Safe to re-run" needs a test: re-run it (or its `--dry-run`) on a copy and say so; otherwise write "safe to re-run: untested".
- Absolute paths everywhere, facts not narrative, under about 250 lines, no passwords, keys or tokens (say where they live), no client, patient or other regulated information (use placeholders like [CLIENT NAME]).

`SUMMARY.md`, exactly (a parent-written one adds a sixth line, see step 8):
```
# <thread title>
Stopped: <one line>
Next: <one line>
Waiting on you: <one line, or none>
Red flags: <none, or each 🔴 on its own line>
Folder: <absolute path>
```
`RESUME-PROMPT.md`: resume <project> from handoff; read `<folder>/HANDOFF.md` first, then any `<folder>/CHANGELOG.md` entries after your own last one, then the 2 to 4 files it names; confirm the disk matches it (for growing files say "entry 147 or later", never an exact count) and report any mismatch; before saying what exists or how something was built, read the asset map and every child folder's HANDOFF.md or SUMMARY.md; start at <next action>; effort <level>; if this thread has children, start each from its own folder's RESUME-PROMPT.md after these checks pass; a "Standing rules" block, how to write to the user first; old transcript at <path>, digest it with `python3 -I "<HANDOFF>/handoff_extract.py" "<path>"` (full path), never read it whole.

**6. Index.** Append one line to `<HANDOFF>/INDEX.md` with a single `>>`: `- <date> | <project> | <title> | transcript <id> | <folder>/HANDOFF.md | parent: <title or none> | next: <one line>`.

**7. Check.** `ls` every path you named. Dry-check the next action against the live state: run its read-only part (`ls` the file it starts with, `git status`, the command's `--help` or `--dry-run`) and confirm the disk matches what section 4 says. Check every clock time you wrote against its source (`git log --format='%h %ci'`, `stat -f '%Sm'` on the file); after a compaction, times from memory drift. Every term is plain or in the glossary. No regulated information. Run `handoff_lint.py <folder> --plans <plan files> --project <project folder>` and clear each 🔴. Run `handoff_secrets.py <folder>` (and the private folder, if any): it reads every file, AUTO-DIGEST included. On a hit, rerun it with `--fix` and confirm it comes back clean. Then run `handoff_rollup.py`.

**Cold read, last, in every mode.** Start a fresh `opus-reviewer` helper with the brief in `references/cold-read.md`: only the handoff files, their sources and the project's checkpoint and drop folders; three questions (what will the next session get wrong, what does the project hold that the handoff doesn't name, run section 4 on paper to done); the checklist there; a challenger pass at 10 or more compactions. Fix each finding or note it in section 10.

**8. Cascade to child threads** (skip for "handoff here only", or when you have no children). Your own files are written first, so a cascade that stalls or runs out of usage loses nothing.
- Read each child's `SUMMARY.md` or `AUTO-DIGEST.md` if present. An idle child you won't wake, whose `SUMMARY.md` is missing or older than its result in your handoff, may get one written by you from that result: add `Written by parent <your title>, <date>, from its report` as a sixth line, so nobody mistakes it for the child's own. Recommend waking a child only if it has live work, a 🔴 flag, decisions in flight, or activity after the point your handoff captured its result. An idle child whose result is already in your handoff (section 12) doesn't need waking; its auto-backup covers it.
- Ask the user **once**, in a poll with the recommended option first: wake the recommended children (name them and why), wake all N, or none. Say that each woken thread spends usage.
- On a yes, message each chosen child (`send_message` to its session; `list_sessions {"linked": true}` gives ids). The message quotes the user's own words of approval, says "write your handoff into `<its folder>`", says the approval covers its own children, and asks it to end with `SUMMARY.md`. Never start a new session for a child; if `start_session` is ever needed, never pass a `cwd` the app refuses (for example a path with unusual symbols); give the path in the brief instead.
- **Write as a child:** when such a message arrives, do steps 0 to 9 into the folder it names. Cascade to your own children without asking again (quote the approval you received). Keep your final reply under 400 characters: your folder path and red-flag count.

**9. Report in chat.** Top: 🔴 red flags, or "🟢 Nothing left behind." Then a tree: your title with Stopped / Next / Waiting on you, and under it each child as a 3-line block (or "pending"). End with your folder path. Don't paste the resume prompt; it's in `RESUME-PROMPT.md`.

**10. When children report back** (the app wakes you after they finish): read each child's `SUMMARY.md`, fill in their folders in section 12, add their red flags to your transfer check, rerun the roll-up, and post the full tree again, red flags first. A child that never answered is a 🔴 flag: "covered only by its auto-backup".

## Update mode

The folder already holds a handoff, written by this thread or by a session on the other account. The other account has read it. Don't rewrite `HANDOFF.md`; tell it what changed. `SUMMARY.md` and `RESUME-PROMPT.md` are rewritten whole.

1. Do Write steps 0 to 3 as usual (pause, find yourself, fence, live check).
2. Harvest only what is new: `handoff_extract.py <transcript id> --since <value from the mode line> --out <scratchpad>/digest.md`, then Write step 4 items 6 to 12. "whole transcript is new" means leave `--since` out. Read the folder's `SUMMARY.md` and the `CHANGELOG.md` entries after your last one, so you don't repeat what another session already logged. After a gap of more than 3 days, or 3 or more compactions since the last entry, sweep all of `HANDOFF.md` for lines that are now false, not only the sections in step 4.
3. Append one entry to `CHANGELOG.md` with a single `>>` (both accounts may write; never rewrite the file). The header is parsed by scripts, so keep it exact, in local time:
   ```
   ## 2026-10-28 21:14 · <account name> · <thread title> · transcript <first 8 characters of your id>
   - Changed: <what was built, decided, sent or ruled, with paths>
   - Decisions: <quoted user words kept apart from Claude's calls>
   - Now: <the exact next action and the file or command it starts with>
   - Waiting on the user: <one line, or none>
   - Red flags: <🔴 lines, or none>
   - Stale in HANDOFF.md: <sections you edited below, or none>
   - SUPERSEDES <YYYY-MM-DD HH:MM of the old line> "<words from the old line>": <the line that replaces it>
   ```
   One `SUPERSEDES` line per flag, next step or ruling that a later event made false. The roll-up retires every flag and next line holding those words, with the new line as the reason. Take the header time from `date` at the moment of writing.
   `<account name>`: the name the tree line shows (set friendly names in `~/.config/handoff/accounts`).
4. Edit only the `HANDOFF.md` sections that are now wrong: usually 1 (transfer check), 4 (resume here), 6 (open decisions), 8 (state on disk). Section 4 opens with a dated `Current state (<date time>)` line. Re-run the section 6 diff against the project's lists and the peers' handoffs. Leave the rest alone.
5. Rewrite `SUMMARY.md` (same 5 lines) and rewrite `RESUME-PROMPT.md` whole, never append: it names the newest session id and the newest `Now:` (`handoff_lint.py` checks both). The roll-up flags either one older than `CHANGELOG.md`.
6. **Fold** when `CHANGELOG.md` holds more than 5 entries: absorb the older ones into `HANDOFF.md`, move them to the end of `CHANGELOG-ARCHIVE.md`, keep the newest 2. A reader then faces at most a handful.
7. Then Write steps 6 to 10 (index line marked "update", check and cold read, cascade, report). Never skip the cold read in Update mode. A child woken by a cascade follows the same rule: Update when its folder has a handoff.

When the other account reopens a thread that shares this folder, the session-start hook tells it, in one line, that new entries are waiting and where to start reading. Nothing prints when nothing is new.

## Roll-up mode

`handoff_rollup.py` rewrites `<HANDOFF>/START-HERE.md`: red flags from every thread (those new since the last roll-up listed first, by thread), then the thread tree (from the app's session records, else folder nesting) with each thread's status and next step, older single-file handoffs, and every open decision. Flags naming a dead pid or a missing lock get "(pid gone, checked <time>)"; a thread that worked past its handoff, or whose CHANGELOG is newer than its SUMMARY, gets a 🔴. A fenced or private folder shows only its id (`private thread <id>`) and is judged by dates alone: a file its local `RESUME.md` names that is newer than the last handoff file (`SUMMARY.md`, or `HANDOFF.md` or `CHANGELOG.md` in the folder it names) gets a 🔴; with no handoff file there is no flag. `SUPERSEDES` lines retire what they name. `--unresumed` lists folders with a handoff that no session resumed. Safe to rerun; `--help` prints the options and an unknown option stops before anything is written. `handoff_tree.py --active-days 7` lists every thread active this week, as trees.

**Retire a superseded flag** instead of deleting it: add `[retired <date>: <why>]` to the flag line, or, in a folder you don't own, append `- <YYYY-MM-DD> · <words the flag contains> · <why, your title>` to that folder's `RETIRED-FLAGS.md` (whole words, 4 characters or more; a file line never retires a standing warning ("never", "do not", "unsafe") or the roll-up's own checks, and stops applying once that folder's handoff is rewritten more than a day after its date; use the inline marker for those). The roll-up then lists it under "Retired (no action)" with the reason, so the next session neither re-does settled work nor loses the history.

## Setup mode

- **Auto-backup** (no usage cost): `mkdir -p ~/.config/handoff && touch ~/.config/handoff/auto`. The plugin's Stop hook then runs `handoff_auto.py` after each turn, at most every 30 minutes per thread, for desktop threads with transcripts over 150 KB. Remove the file to turn it off.
- **Fence:** one term per line in `~/.config/handoff/fence` (a project folder name, a client or program name). Threads whose title or folder contains a term get only `POINTER.md`; nothing from them is copied. A `private: <term>` line keeps the full handoff and auto-backup outside `<HANDOFF>` and puts only `POINTER.md` there, so updates keep working. Add one `handoff_path: <project folder> = <folder>` line per private project (for example `handoff_path: ~/Work/notes-app = ~/Work/notes-app/handoff-notes`): that folder is the only place inside a project a private thread writes, as `<folder>/<id>/`, with a `*` `.gitignore`. Nothing is guessed: not the working folder, not the project the transcript edited most. The folder is refused with a 🔴 when it is an app workspace, sits under a site root (a host or site-tool config such as a Hugo `config.toml` with `baseURL` or `config/_default/`, `_headers`, `_redirects`, `_routes.json`, `_config.toml`, `CNAME`, `.nojekyll`, a `package.json` script that runs a site tool or deploy command, a pages workflow, an `index.html` in the folder or any folder above it) or is a folder a build or deploy file would publish, at any depth, on the path as written and on its real path. Name a folder outside any website project; the check can't see a site in a sibling folder. The folder must start with `/` or `~` and sit outside `<HANDOFF>` and any handoff folder beside it; a relative one or one in a handoff folder is refused with a 🔴 too. A folder elsewhere in Dropbox is fine. A named folder inside a synced project still syncs. Without a usable line it falls back to `~/.claude/handoffs-private/<id>/`, on this Mac only and not synced. The shared folder is `private-<id>`; the readable name, the matched fence line and every path live in the local `RESUME.md`. A thread is hidden the same way when its shared folder is `private-<id>` or holds `POINTER.md` (a resumed session with a plain title), or when its parent is hidden. Everything written to `<HANDOFF>` and START-HERE masks each fence word with the whole word around it, so a glued term (`TermSite`) goes too. Pick distinctive terms of 5 or more characters: a short or common term (`art`, `start`) hides every word that holds it (`restart`, `charts`), in every handoff. `handoff_lint.py` warns about such a term with its line number only. When a hidden folder's tier can't be read, the thread is treated as fenced. Handoff files already in a private thread's `<HANDOFF>` folder are flagged by `handoff_tree.py` and the auto-backup, never moved or deleted: move them by hand.
- **Redaction:** every script redacts passwords, PINs, keys, tokens and private keys before it writes. Add your own words, one per line, to `~/.config/handoff/redact`.
- **Folder:** write the handoff folder's path into `~/.config/handoff/dir`.
- **Usage alert:** in the desktop app, create a scheduled task every 6 hours whose prompt reads `get_usage`; when the weekly limit passes 85%, it sends one notification that week asking whether to back up the week's threads (`handoff_tree.py --active-days 7`). It never runs the backups itself, because each handoff spends usage. Check on its first run that the scheduled session can call `get_usage`.
- **Tidy:** `handoff_tree.py --tidy` moves child folders inside their parent's folder, judged by each folder's original thread only.
- **Account names:** lines like `1a2b3c4d = Personal` in `~/.config/handoff/accounts` (the id is the account folder under the app's `claude-code-sessions`). Changelog entries and tree lines then show the name.
- **Merge duplicates** (folders made before 1.4.1, when a resumed thread got its own folder): `handoff_merge.py` shows the plan and moves nothing. Show it to the user; lines marked GUESS need their call. `handoff_merge.py --apply [--skip "<folder name>"]` copies the whole handoff folder to a dated backup first, then merges. Files never overwrite; a clash gets the session id in its name.
