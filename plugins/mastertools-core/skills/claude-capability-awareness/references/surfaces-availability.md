# Surfaces & availability — `VOLATILE`

`verified: 2026-12-13` · `Recheck by: 2027-01-12` ⚠️ **This is the churn file.** If today is past the recheck date, fetch articles `15520349` + `13345190` before asserting anything here. Plan availability and rollout status change fastest of all facts in this skill.

## Surface matrix (as of 2026-12-13) `[OFFICIAL]` (https://support.claude.com/en/articles/15520349, accessed 2026-12-13)

| Capability | Desktop (macOS/Win; Linux beta) | Web | Mobile (iOS/Android) |
|---|---|---|---|
| Cowork sessions (start, steer, review, resume) | ✅ all paid plans | ✅ Pro/Max/Ultra/Team (Team beta); Enterprise when an owner enables it | ✅ same as web |
| Connectors, skills and plugins | ✅ | ✅ | ✅ |
| Local file read/write | ✅ direct | via desktop app open on that computer | via desktop app open |
| Browser use (built-in browser or Claude in Chrome) | ✅ | via desktop app | via desktop app |
| Computer use (real screen) | ✅ Pro/Max/Ultra; Team/Enterprise beta | via desktop app | via desktop app |
| Artifacts created Aug 19, 2026 or later | ✅ | ✅ | not listed |
| Live artifacts created before Aug 19, 2026 | ✅ desktop-only | ❌ | ❌ |
| Local connectors and plugins with local MCP servers | ✅ desktop-only | ❌ | ❌ |
| Scheduled tasks | ✅ | ✅ | ✅ |
| Projects | ✅ incl. local-folder projects | ✅ | ✅ |
| Notifications | — | — | ✅ push when a task finishes or needs input |

## Cloud sessions `[OFFICIAL]` (https://support.claude.com/en/articles/15520349, accessed 2026-12-13)

- Cloud Cowork runs on **Anthropic's servers**; sessions and files save to the Claude account and are available across desktop, web and mobile.
- **Work continues in the background.** Scheduled tasks run with **no device online**.
- **Since October 6, 2026 (Pro, Max, Ultra):** new Cowork tasks run in the cloud on every surface; the "Only on your computer" setting was removed and there is no setting to choose where a task runs. Tasks started on the computer before the change stay local and say so in a banner. Users still set to computer-only move to the cloud the next time they open the desktop app; this can't be reversed.
- Folders stay on the computer. Claude reaches only connected folders, through the desktop app, **only while it is open**, and fetches copies of the files it needs (deleted with the session).
- To keep work on the computer, the page points to **Claude Code in the desktop app** (`/port-task-data` imports a downloaded Cowork task).
- Chat and Cowork unified: Pro, Max and Ultra have the combined experience; Team and Enterprise need the "Chat and Cowork unified" setting. Others pick "Cowork" in the message box.
- Team and Enterprise: "Run Cowork in the cloud" is a separate org toggle, on by default for Team and off by default for Enterprise. With the HIPAA configuration it isn't available (https://support.claude.com/en/articles/13455879, accessed 2026-12-13).
- The **Chrome side panel** (all paid plans) starts a Cowork session directly and can read the current tab without the desktop app; driving a browser as part of a task needs the desktop app open.

## Dispatch — retired `[OFFICIAL]` (https://support.claude.com/en/articles/13947068, accessed 2026-12-13)

- Dispatch (message Claude from the phone, work runs on the desktop) **has been retired**. The page names two replacements: **Projects** (beta) and **Cowork in the cloud**, and says they don't match Dispatch feature for feature.
- Claude Code's **Remote Control** is unaffected.
- Tasks that use local files, apps or a browser still need the computer awake with Claude Desktop open.
- If a user asks for Dispatch: route to a cloud Cowork task (from any surface) or a project; don't promise Dispatch.

## Plans & cost `[OFFICIAL]` `VOLATILE` (https://support.claude.com/en/articles/13345190, accessed 2026-12-13)

- Cowork is included in **paid plans: Pro, Max, Ultra, Team and Enterprise**; Enterprise access may depend on an owner enabling it. Not Free.
- Multi-step tasks **use more of the allowance than quick chat questions** ("each step Claude takes uses tokens"). Mitigations `[OFFICIAL]` (https://support.claude.com/en/articles/13345190, accessed 2026-12-13): group related work into one task; start a new conversation for unrelated work; say when only a quick answer is needed; check Settings → Usage.

## Memory & persistence boundaries `[OFFICIAL]` `SEMI`

- **In cloud sessions, Claude starts from what it remembers from chats, and Cowork findings carry back to chat.** Turning "Memory" off in the "+" menu before the first message keeps one task out of memory (https://support.claude.com/en/articles/13345190, accessed 2026-12-13).
- Projects: their own instructions, scheduled tasks, context and memory; what Claude learns in one project doesn't carry to other projects. Projects also share memory with chats outside projects unless "Use account memory" is turned off on the project's page (https://support.claude.com/en/articles/14116274, accessed 2026-12-13).
- Projects are on every surface; projects tied to a local folder support Cowork on desktop only, and Cowork does not change project contents (https://support.claude.com/en/articles/15520349, accessed 2026-12-13).
- **Global instructions** (Settings → Cowork; in the unified experience, Settings → Your Claude → Instructions for Claude) apply to every session; folder instructions add project-specific context when a local folder is selected on desktop (https://support.claude.com/en/articles/13345190, accessed 2026-12-13).
- **Sessions can't be shared**; individual artifacts can (https://support.claude.com/en/articles/13345190, accessed 2026-12-13).
