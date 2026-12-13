# AE AI Assistant and AE's built-in MCP server (PRE-RELEASE, read 2026-12-08)

> **Pre-release.** Everything here was read from the shipped app files of AE 2027 (27.0.0.78) and AE (Beta)
> (27.1.0.63) on macOS on 2026-12-08, plus one live test, not from Adobe documentation. Both features are
> pre-release and can change with any beta. **Recheck by 2027-03-01, or at the next AE Beta, whichever comes
> first.** Re-verify before quoting any of it as current.

## Status
| Thing | State on 2026-12-08 (source: app files, AE 27.0.0.78 / AE (Beta) 27.1.0.63) |
|---|---|
| AI Assistant (beta) panel | Ships in AE Beta. Runs in Adobe's cloud, uses Firefly credits, asks before acting, can't run scripts yet, no model choice. |
| Assistant skills | Work in AE Beta. AE 2027 needs Adobe's beta flag `AE.AIAssistant.SkillsWindow`. |
| Built-in MCP server | Present in both apps, off. A debug flag did not start it: likely switched on by Adobe. Adobe has posted that a private beta is planned for early 2027 (public Adobe post; URL not recorded, recheck). |

## Skills shared with Claude
- Same format as Claude skills: one folder per skill with a `SKILL.md` and a `---` header. Supporting files are read.
- Folder: `~/Documents/Adobe/Common/Assets/Assistant Skills/After Effects/` (`/Premiere/` for Premiere). Per user, per Mac.
- Stricter header than Claude: `name` must equal the folder name (`[a-z0-9-]`, max 64); `description` must start with a
  letter or number, or use a `>-` block. A quoted value fails to load. Check with `tools/lint_skill_adobe.py` from the
  Master Tools repo root (it takes skill folders as arguments).
- The Assistant can create, edit, rename and delete skills there. Copy skills in; never symlink the master copy.
- Live test, AE (Beta) 27.1.0.63, 2026-12-08: one skill copied to both sides; Claude and the Assistant each answered 3/3
  questions from it and named it.
- Write the rules and values once. Where a step needs a tool, give one short line per app.

## The MCP server (when Adobe turns it on)
Source for this section: app files, AE 27.0.0.78 and AE (Beta) 27.1.0.63, read 2026-12-08. The server could not be
started, so none of this is tested.
- Endpoint `http://localhost:3100/aftereffects/mcp`, bound to 127.0.0.1. Auth mode NONE or TOKEN (bearer). Turn the token on.
  The token sits in AE's prefs as plain text: keep it in Claude's user config, never in a project folder or repo.
- Switch: Beta Features > MCP Server (Adobe's text: lets "AI coding assistants like Cursor and Claude" control After Effects).
- Tools: inspect, create, edit (effects, values, keys, expressions), layer, shape, text, rig (expression rigs), render, manage,
  pipeline, Run UXP Script (JS with an `ae` object; sync calls are one undo step). A native tool renders a comp frame and
  returns a PNG. Errors come back typed (invalid_arg, not_found, ae_rejected, render_failed...).
- The Assistant's own server (port 4111, path `aftereffects/assistant/mcp`, new token every launch) is for Adobe's panel. Don't use it.

## What this changes for AE tooling
- Until the MCP server ships, the route stays: write a guarded .jsx, run it, read its log.
- When it ships, test first on a scratch project: read the project, one undoable change, one frame back, list skills.
  Pass = all four. Then prefer MCP for inspect/edit loops and keep .jsx for batch and team tools.
