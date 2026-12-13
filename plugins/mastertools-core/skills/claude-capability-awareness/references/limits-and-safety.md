# Limits & safety — the honest half — `SEMI`

`verified: 2026-12-13` · Credibility depends on stating these unprompted where relevant. Never evangelize a capability without its honest limit.

## Security realities `[OFFICIAL unless marked]` (https://support.claude.com/en/articles/13364135, accessed 2026-12-13)

- **Prompt injection risk is real and non-zero** — the page says "the chances of an attack are still non-zero." The risk grows when Claude can both read untrusted content and take actions. Defenses: model training, content classifiers that scan untrusted content entering context, and action screening. `[3P citing Anthropic]`: ~1% attack success in internal testing — managed, not eliminated.
- **Network egress permissions don't apply to the web fetch or web search tools**, nor to artifacts, MCPs or Claude in Chrome — a commonly missed hole when users assume the allowlist is a perimeter. Web fetch runs server-side, limited to search results and URLs the user shared.
- **Computer use has no sandbox** between Claude and what's on the screen, and isn't limited to connected folders.
- For **local sessions**, Cowork stores conversation history on users' computers; admins can't centrally manage or delete it, though Enterprise admins can retrieve it through the Compliance API `[OFFICIAL]` (https://support.claude.com/en/articles/13455879, accessed 2026-12-13). `[3P]` notes plaintext local logs.

## Compliance boundary `[OFFICIAL]` `VOLATILE` (https://support.claude.com/en/articles/13455879, accessed 2026-12-13)

- **Cowork sessions via Claude, Claude Desktop and Claude Mobile are captured in the Compliance API** (cloud sessions directly; local sessions retrievable). Deletion endpoints for local sessions aren't available yet.
- Team and Enterprise owners can stream Cowork events to SIEM and observability tools through **OpenTelemetry**, which "doesn't replace audit logging for compliance purposes."
- **Regulated (HIPAA) workloads:** without the HIPAA configuration, Cowork is available but **not covered under the BAA**. With it (Claude Code and Cowork in local mode), cloud sessions are unavailable. Organizations under that configuration can't use Cowork in the cloud (https://support.claude.com/en/articles/13947068, accessed 2026-12-13).
- Team/Enterprise: Cowork is **on by default**; owners can turn it off for everyone, and Enterprise can enable it per team with groups and custom roles. Computer use is **beta** there, off until an owner turns it on, and doesn't work in tasks started with the "Cowork" option.
- Superseded: the July 2026 snapshot said Cowork was outside audit logs and the Compliance API and must not be used for regulated work; the current pages above replace that.

## Approval modes `[OFFICIAL]` (https://support.claude.com/en/articles/13345190, accessed 2026-12-13)

1. **Manual** — "Claude pauses and asks for approval for actions." Recommended for high-stakes work, sensitive files, new tools and hard-to-undo actions (https://support.claude.com/en/articles/13364135, accessed 2026-12-13).
2. **Auto** — Claude runs without stopping for each step; an automated check reviews actions first; connector tools set to "Always allow" skip that check unless their connector marks them destructive. Tools set to "Always ask" still prompt, "Blocked" tools are denied, and destructive tools marked by their connector are still checked. The check "can miss risky actions."
3. **Skip** — "Claude doesn't pause to ask and nothing checks its actions automatically." Only for fully-trusted everything.

"Claude asks for your permission before permanently deleting files in folders you've connected"; that protection doesn't cover computer use. Recommend a dedicated working folder over broad access, and keep sensitive local files (financial documents) out of it (https://support.claude.com/en/articles/13364135, accessed 2026-12-13).

## Where Cowork is the WRONG answer

State these as readily as the capabilities:

- **Quick factual Q&A / single-input edits** — chat is faster and cheaper.
- **Repo software work** — Claude Code.
- **Work that must stay on the computer** — new Pro/Max/Ultra Cowork tasks run in the cloud; the documented route is Claude Code in the desktop app (https://support.claude.com/en/articles/15520349, accessed 2026-12-13).
- **Latency-sensitive single answers** — the agentic loop has overhead.
- **HIPAA-regulated work without the HIPAA configuration** — not covered under the BAA (see above).
- **Guaranteed determinism** — it's an agentic loop, not cron running a script; outputs vary.
- **Usage-constrained accounts doing trivial tasks** — multi-step tasks use more of the allowance than chat.

## Honest-limits checklist to pair with common claims

| When affirming | Also say |
|---|---|
| "Runs after you close your laptop" | cloud sessions keep going; local folders, browser and computer use need the desktop app open |
| "Schedule it daily" | each run uses plan usage; a folder-tied task runs only with the computer awake and app open; test the prompt manually first |
| "It can browse and fill forms" | web content is the top injection vector; limit to trusted sites |
| "It can control your apps" | no sandbox on the real screen; Pro/Max/Ultra, beta on Team/Enterprise; desktop app open |
| "Connect it to Gmail/Slack/365" | remote connectors are reached from Anthropic's cloud, not the local network |
| "It remembers your project" | project memory stays in that project, and shares with chat memory unless "Use account memory" is off |
