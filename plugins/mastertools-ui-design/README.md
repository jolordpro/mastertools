# Master Tools UI Design

A taste layer for UI work in Claude Code.

- **`design-taste`** turns a user's design picks into build rules by job, ranks options with a taste judge, and carries a canon of shipped UI with a pattern library. A 1 to 5 dial sets how conventional the result is.

**Needs:** Python 3 for the logging and scoring scripts (standard library only). Node 22 or later and Google Chrome for `scripts/check.mjs` and `scripts/shoot.mjs`, which start Chrome from `/Applications/Google Chrome.app`, the standard macOS install path. Both scripts use Node's built-in WebSocket, on by default from Node 22 ([Node.js globals docs](https://nodejs.org/api/globals.html#websocket), accessed 2026-12-13). Without Node and Chrome the contrast, tap-target and screenshot checks can't run, and neither can the screen captures a taste round is built from; the judge and the logs still work. When either is missing, both scripts stop with exit code 2 and a plain message. The `mastertools-core` doctor reports a missing Node; it does not look for Chrome.

## How to use it

1. **Run a taste round first.** Ask Claude to "run a taste round". The profile ships blank on purpose, so until a first round fills it, every design leans on the canon and the pattern library alone. A round is capped at about 20 minutes of picks between real shipped screens, then saves and stops. The first round captures screens with `shoot.mjs`, so it needs Node and Chrome. The filled profile lives in `~/.config/mastertools/design-taste/` by default (or the folder named in `~/.config/mastertools/design-taste.dir`), outside the plugin, so updates never touch it.
2. Ask for UI as usual: a homepage, a settings screen, a sign-in flow. The skill builds two to four options for the same screen, checks contrast and tap targets, has a fresh judge rank them, and shows the top pick first.
3. Pick one, or say what to change. Each pick and correction is logged as a design attribute only, never as page copy or client data.
4. Steer with "dial 2", "more proven", "more expressive" or "why this?".
5. Now and then, ask to "improve my taste skill". It proposes profile edits backed by the logged picks and applies them only after approval.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-ui-design@mastertools-stable
```

MIT license.
