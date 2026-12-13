# Master Tools core

Working rules for creative work in Claude Code, loaded at the start of every session.

- **Always-on rules from a profile.** A short profile file sets a name, pronouns, how technical answers get, banned words and house rules. Start from `profiles/EXAMPLE.md` in the repo. Without a profile, the rules speak of "the user".
- **Model routing**, with three helper agents: an Opus builder, an Opus reviewer and a Sonnet worker.
- **`sequence`**: a build method for work that spans sessions, with a checkpoint that survives compaction.
- **`claude-capability-awareness`**: a check before saying Claude can't do something.
- **`setup`**: typed as `/mastertools-core:setup`. Asks five questions (name, pronouns, tech level, banned words, how strict) and writes the profile. `add <preference>` appends one house rule, `paste` prints a short version for the Claude chat apps, and `doctor` lists any missing tool with the command that installs it.
- **Hooks**: a notice when automatic compaction is close (once an auto-compact window is set), and a guard that postpones automatic compaction while the project's PROGRESS.md says `Safe to compact: no`, for up to 2 hours. An optional review gate, off until the profile sets `review_gate:`, holds render commands after an /elevate or /motion-critique ask until that skill's notes are written; "render now" lifts it.

## Install

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
```

Needs: Python 3, jq and bash. Built and tested on macOS; /mastertools-core:setup doctor lists anything missing. A new Claude Code session picks up the rules. The modules (After Effects, Cinema 4D and Redshift, motion, writing and more) are listed in the repo README.

MIT license.
