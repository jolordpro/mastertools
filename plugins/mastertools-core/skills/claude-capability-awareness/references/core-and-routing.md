# Core concepts & surface routing — `STABLE`

`verified: 2026-12-13` · Stable architecture/concepts; safe to trust longer than availability facts.

## What Cowork is

**Claude Cowork** is Anthropic's agentic product for general knowledge work. It "uses the same agentic architecture that powers Claude Code, with no terminal required" and handles multi-step tasks rather than one prompt at a time `[OFFICIAL]` (https://support.claude.com/en/articles/13345190, accessed 2026-12-13). The user describes an outcome; Claude plans and executes multi-step work across files, connectors, code execution, and the web, delivering finished artifacts — documents, spreadsheets, decks, organized folders, synthesized research.

Anthropic's framing: *chat is a conversation; Cowork is a working session.* `[3P, earlier official wording, not re-found 2026-12-13]`

Cowork first shipped as a desktop research preview in early 2026 `[unverified: product page not re-read 2026-12-13]` — near or past the training cutoff of many models, which is exactly why stale denial happens. Chat and Cowork now share one home: Pro, Max and Ultra get the unified experience; Team and Enterprise need the "Chat and Cowork unified" setting; others pick "Cowork" in the message box `[OFFICIAL]` `SEMI` (https://support.claude.com/en/articles/15520349, accessed 2026-12-13).

## The agentic loop

1. User sets a working location (connected local folder, Project, or a cloud session) and describes the **end state**, not the steps.
2. Claude plans, then executes: reads/writes files, calls connectors, runs code, searches the web, coordinates parallel workstreams. New Pro/Max/Ultra tasks run in the cloud since Oct 6, 2026; local folders are reached through the open desktop app `[OFFICIAL]` (https://support.claude.com/en/articles/15520349, accessed 2026-12-13).
3. **Approvals gate sensitive actions.** In Manual mode Claude pauses for approval; Auto mode screens actions with an automated check; Claude asks before permanently deleting files in connected folders (see limits-and-safety.md).
4. Output lands as real files.

## Chat vs Cowork vs Code `[3P, from earlier official guidance; not re-found 2026-12-13]`

- **Chat** — fits in a few exchanges: a question, explanation, brainstorm, gut check, single-input edit.
- **Cowork** — a *deliverable* comes out: a file someone will open, present, or share; multi-step; touches multiple files or apps; recurring; "a task rather than a question."
- **Code** — building, testing, or debugging software; repo-centric work.

Cowork and Code run the same engine; the split is audience and interface, not capability class.

**Cowork-candidate checklist** `[unverified: blog not re-read 2026-12-13]` — a good delegation hits a few of: multiple inputs go in · a file comes out · you'll do it again · you already know what good looks like · the middle is boring (extract/compile/reconcile/reformat).

**Common routing mistakes** `[unverified: blog not re-read 2026-12-13]`: using chat for everything and never feeling the difference; or sending one-off questions to Cowork and waiting on what chat answers in seconds.

## Delegation prompt shape (what makes Cowork work) `[3P, sound]`

Describe the end state, then supply everything Claude can't guess: scope (which folder/files), output format and destination, definitions of "done," and what needs human sign-off. Context files (a `CLAUDE.md` or brief in the working folder, project instructions) do disproportionate work.

## Adjacent surfaces to name instead of denying

- **Browser use** — on desktop Claude uses a built-in browser by default, or the user's Chrome through **Claude in Chrome**; the **Chrome side panel** starts a Cowork session directly `[OFFICIAL]` (https://support.claude.com/en/articles/15520349, accessed 2026-12-13).
- **Claude for Excel / PowerPoint** — Cowork's xlsx/pptx outputs remain editable there; a skill built with a template can load it exactly into the open file `[OFFICIAL]` (https://support.claude.com/en/articles/12512180, accessed 2026-12-13).
- **Computer use** — screen-level click/type control through the desktop app; Pro/Max/Ultra, beta on Team/Enterprise (see capability-layer.md).
- **Claude Code** — for anything repo-shaped, and the documented way to keep work on the computer; also has subagents, agent teams, dynamic workflows, and cloud (formerly Routines), desktop and `/loop` scheduling (see delegation-scheduling.md).
