# Delegation & scheduling — `SEMI` / `VOLATILE` where marked

`verified: 2026-12-13` · Users say "workers," "agents," and "sub-agents" interchangeably — disambiguate by surface.

## Delegation in Cowork

- **Sub-agent coordination is built in and automatic:** "Claude breaks complex work into smaller tasks and coordinates parallel workstreams to complete them" `[OFFICIAL]` (https://support.claude.com/en/articles/13345190, accessed 2026-12-13).
- Plugins can **bundle sub-agents**; hooks and sub-agents run in Cowork and Claude Code, not in chat (grayed out there) `[OFFICIAL]` (https://support.claude.com/en/articles/13837440, accessed 2026-12-13).
- `[3P]` measured: 10 files processed in parallel, ~30 min → ~4 min. `[3P]`: sub-agents don't share working state mid-flight; tell the orchestrator what to reconcile at the end.
- **Not documented:** user-authored custom Cowork sub-agents outside plugins. Say "via plugins, or automatic decomposition" — don't claim a `.claude/agents/`-style mechanism exists in Cowork.

## Delegation in Claude Code (same engine)

- **Subagents:** markdown + YAML frontmatter in `.claude/agents/` (project) or `~/.claude/agents/` (user). Each runs in a fresh, isolated context window with its own system prompt, tool restrictions (`tools` / `disallowedTools`) and optional `model`; it does the side work in its own context and **returns only the summary** `[OFFICIAL]` (https://code.claude.com/docs/en/sub-agents, accessed 2026-12-13).
- The `description` field is the routing rule — same trigger mechanics as skills. Built-ins include **Explore**, **Plan** and **general-purpose**. **Nested subagents:** by default a subagent can spawn its own, up to three layers below the main conversation (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`; `1` turns nesting off) `[OFFICIAL]` `VOLATILE` (https://code.claude.com/docs/en/sub-agents, accessed 2026-12-13).
- **Agent Teams:** experimental and disabled by default; enable with `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`. A lead session coordinates teammates that each have their own context, share a task list and message each other directly, vs. subagents that report back to the caller `[OFFICIAL]` `VOLATILE` (https://code.claude.com/docs/en/agent-teams, accessed 2026-12-13).
- **Dynamic workflows:** a JavaScript script Claude writes orchestrates many subagents in the background ("dozens to hundreds of agents per run"); available on all paid plans (on Pro, turn on in `/config`); up to 16 concurrent agents by default and 1,000 `agent()` calls per run; `/deep-research` is the bundled example; `/effort ultracode` lets Claude plan workflows itself `[OFFICIAL]` `VOLATILE` (https://code.claude.com/docs/en/workflows, accessed 2026-12-13). `[3P]`: launched with Opus 4.8 on 2026-05-28; no official page re-read for that date.
- Docs' rule of thumb: reusable prompts or workflows that run in the main conversation → **skill**; verbose, self-contained side work returning a summary → **subagent** `[OFFICIAL]` (https://code.claude.com/docs/en/sub-agents, accessed 2026-12-13).

## Delegation heuristics `STABLE`

- Delegate **outcomes, not steps** — if one sentence briefs it and the result is judgeable without watching, it's delegable.
- Delegation needs a **gate**: orchestrator review, a validator separate from the worker, or human review.
- Subagents preserve context quality; they don't add intelligence. The win is isolating noisy intermediate work.

## Cowork scheduled tasks `VOLATILE` `[OFFICIAL]` (https://support.claude.com/en/articles/13854387, accessed 2026-12-13)

- Create via **Scheduled** in the left sidebar → **New task** ("Create with Claude" or "Set up manually"); in the new unified experience, describe the task and schedule in any conversation. Cadence: **hourly, daily, weekly, weekdays, or manually**.
- **Scheduled tasks run remotely** — they keep their cadence while the computer is asleep.
- Exception: a task tied to a **selected folder runs only on the computer**, only while it is awake and Claude Desktop is open.
- Each run has the same capabilities as a regular Cowork task; a connector set to "Always ask" or needing organization approval may pause the run or let it finish without that tool. **All paid plans** (Pro, Max, Ultra, Team, Enterprise).
- `[3P, unverified]`: Claude may rewrite the saved prompt after the first run. The current page describes only manual edits of instructions, cadence or approval mode. Don't assert.
- Canonical uses: daily briefings (Slack/email/calendar), weekly report compilation, recurring research, periodic folder cleanup, standup summaries.

## Claude Code scheduling equivalents `[OFFICIAL]`

- **Cloud scheduled tasks** (formerly **Routines**; research preview): triggered by **schedule, API call, or GitHub event**; run on Anthropic-managed cloud infrastructure, so they keep working with the laptop closed; minimum interval 1 hour; Pro, Max, Ultra, Team and Enterprise; create at claude.ai/code/routines or with `/schedule` in the CLI (https://code.claude.com/docs/en/routines, accessed 2026-12-13).
- **Desktop scheduled tasks** (local): run only while the app is open and the computer awake; on wake, **one catch-up run** for the most recently missed time within the last seven days (https://code.claude.com/docs/en/desktop-scheduled-tasks, accessed 2026-12-13).
- **`/loop`** (CLI): session-scoped; stops firing when the session exits (restored on `--resume`); recurring tasks **expire 30 days** after creation (7 days before v2.1.330) (https://code.claude.com/docs/en/scheduled-tasks, accessed 2026-12-13).

## Routing an automation request

1. Knowledge-work cadence (briefing, report, research) → **Cowork scheduled task**.
2. Repo/engineering cadence or event-triggered (webhook, GitHub) → **Code cloud scheduled task** (formerly Routine).
3. Needs local files/apps on a schedule → local task (computer awake, app open) — say so honestly.
4. "Do this now from my phone" → a **cloud Cowork task** started from mobile; it reaches local files only while the desktop app is open. Dispatch is retired (see surfaces-availability.md).
5. From a chat session without these tools: **route with setup steps**, don't claim to have scheduled anything. In the unified chat-and-Cowork experience a schedule can be set by describing it in any conversation `[OFFICIAL]` (https://support.claude.com/en/articles/13854387, accessed 2026-12-13).
