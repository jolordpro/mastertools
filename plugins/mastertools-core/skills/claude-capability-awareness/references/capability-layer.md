# The capability layer: skills, plugins, connectors — `SEMI`

`verified: 2026-12-13`

## Agent Skills

- A skill = a folder with `SKILL.md` (YAML frontmatter name+description, markdown body; optional `scripts/`, `references/`, `assets/`). Skills follow the **Agent Skills open standard** (agentskills.io), which works across multiple AI tools; outside Claude Code only the spec's fields apply `[OFFICIAL]` (https://code.claude.com/docs/en/skills, accessed 2026-12-13).
- **Progressive disclosure:** descriptions are in context so Claude knows what's available; the full skill loads only when invoked `[OFFICIAL]` (https://code.claude.com/docs/en/skills, accessed 2026-12-13).
- **The description IS the trigger.** Claude matches requests against descriptions; put the key use case first, since description plus `when_to_use` is cut at 1,536 characters in Claude Code's skill listing `[OFFICIAL]` (https://code.claude.com/docs/en/skills, accessed 2026-12-13). Name concrete trigger phrases; undertriggering is the common failure `[3P, consistent w/ official]`.
- Built-in Anthropic skills for **Excel, Word, PowerPoint and PDF** are available to all users and load automatically when code execution and file creation are on `[OFFICIAL]` (https://support.claude.com/en/articles/12512180, accessed 2026-12-13). `[unverified]`: canvas-design.
- Requires **code execution enabled**. Available on **Free, Pro, Max, Ultra, Team and Enterprise**. Enterprise owners must confirm code execution, file creation and Skills are on; Team has them on by default. The **skill sharing toggle is on by default** for Team, and for Enterprise plans that haven't set a skills preference. In HIPAA-ready or other regulated orgs, skills and sharing are off by default, and Enterprise group sharing is off by default `[OFFICIAL]` `VOLATILE` (https://support.claude.com/en/articles/12512180, accessed 2026-12-13).
- Managed in **Customize** (claude.ai/customize, Discover tab), one directory for skills, connectors and plugins. **Skills installed from the directory are view-only** — download, modify, re-upload to edit `[OFFICIAL]` (https://support.claude.com/en/articles/14328846, accessed 2026-12-13).
- Invocation: automatic on relevance, or manual via the **"/" slash menu** (documented for the Microsoft 365 add-ins sidebar) `[OFFICIAL]` (https://support.claude.com/en/articles/12512180, accessed 2026-12-13).
- Superseded heuristic: an older third-party note put the skill listing at ≈2% of the context window. Use the documented 1,536-character cut above instead.
- Skills built with a template can load that template exactly into the file open in **Claude for Excel / PowerPoint** `[OFFICIAL]` (https://support.claude.com/en/articles/12512180, accessed 2026-12-13).

## Plugins

- "Each plugin bundles **skills, connectors, and sub-agents** into a single package," and brings skills and commands `[OFFICIAL]` (https://support.claude.com/en/articles/13837440, accessed 2026-12-13). Claude Code plugins also carry hooks, agents, MCP servers and more (https://code.claude.com/docs/en/plugins-reference).
- **Asymmetry that matters for routing:** plugin skills work in chat *and* Cowork; **hooks and sub-agents run in Cowork and Claude Code, not in chat** (grayed out there) `[OFFICIAL]` (https://support.claude.com/en/articles/13837440, accessed 2026-12-13).
- Marketplaces: **Knowledge Work** (added by default), Life Sciences, Financial Services, Legal; marketplaces from a repository (GitHub, or public repos on gitlab.com or bitbucket.org); organizations can limit which marketplaces users add. Org plugins can be **installed by default** (user can turn off) or **required** (can't be turned off or removed) `[OFFICIAL]` `VOLATILE` (https://support.claude.com/en/articles/13837440, accessed 2026-12-13).
- Anthropic provides a plugin that helps build custom plugins from scratch `[OFFICIAL]` (https://support.claude.com/en/articles/13837440, accessed 2026-12-13). `[unverified]`: the plugins repo's license and the `/setup-cowork` command; the current page names neither.

## Connectors

- MCP-based integrations such as Gmail, Google Drive, Microsoft 365 and Slack `[OFFICIAL]` (https://support.claude.com/en/articles/14128542, accessed 2026-12-13); the directory's Connectors tab lists the catalog `[OFFICIAL]` (https://support.claude.com/en/articles/14328846, accessed 2026-12-13). `[unverified]`: Notion, DocuSign and Google Calendar by name. `[unverified]`: Microsoft 365 write tools (draft/send mail, calendar, OneDrive/SharePoint files); not re-checked.
- **Remote custom connectors are reached from Anthropic's cloud**, not the local network, in Cowork too; the server must be reachable over the public internet from Anthropic's IP ranges on port 443. Servers on a private network, behind a VPN or firewall won't connect unless Anthropic's ranges are allowed. Local MCP servers in `claude_desktop_config.json` use the local network but cloud Cowork sessions can't use them `[OFFICIAL]` (https://support.claude.com/en/articles/11175166, accessed 2026-12-13).

## Tool-preference order when acting `[OFFICIAL]` (https://support.claude.com/en/articles/14128542, accessed 2026-12-13)

Cowork uses the most precise tool first:
1. **Connectors** — fastest, most reliable.
2. **Browser** (the desktop app's built-in browser, or the user's Chrome through Claude in Chrome) — when no connector exists for the site/tool (https://support.claude.com/en/articles/15520349, accessed 2026-12-13).
3. **Screen interaction (computer use)** — last resort; slower, more error-prone.

## Computer use `[OFFICIAL]` `VOLATILE` (https://support.claude.com/en/articles/14128542, accessed 2026-12-13)

- **Pro, Max and Ultra** in Cowork and Claude Code in the desktop app, and Claude Code in the terminal on a Mac. **Team and Enterprise: beta, off until an owner turns it on**; there it works in the new unified experience and the Code tab, not in tasks started with the "Cowork" option.
- macOS and Windows desktop app (background operation needs macOS 15 or later). Linux isn't named.
- "Computer use has no sandbox between Claude and your applications": it clicks, types and navigates on the real desktop.
- Safeguards: permission before accessing each app; a user blocklist; many investment, trading and crypto apps are **view-only** (Claude can see them but not click or type); prompt-injection scanning while it uses the computer. The computer must be awake with Claude Desktop open.
