# Master Tools

Claude doesn't know the craft. A good setup takes months.

Master Tools is that setup, already built: one core of working rules for creative work, plus modules that add the craft. It runs in Claude Code.

The core is always in. Work gets a check before it counts as done. A profile sets a name, pronouns, how technical the answers get, and the words Claude never uses. Model routing, a build method for longer jobs and safety hooks come with it.

## Install

Two lines in a terminal install the core:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
```

Each module is one more line, with its name from the list below:

```bash
claude plugin install mastertools-writing@mastertools-stable
```

A new Claude Code session picks up the setup. The writing module's `tighten` skill works with no setup at all: ask Claude to tighten a draft, and it files the text down against a written ruleset.

## Modules

- **After Effects** · `mastertools-after-effects` · Scripts, expressions or panels for After Effects, even small ones.
- **Cinema 4D, Redshift and shot polish** · `mastertools-c4d-redshift` · Cinema 4D and Redshift rendering, polish notes on 3D and After Effects shots, and plans for comping CG into live footage.
- **Career for motion designers** · `mastertools-career` · A senior-level job hunt or portfolio audit as a motion designer.
- **Claude API developer** · `mastertools-developer` · Prompt caching checks for apps built on the Claude API.
- **Frames and layout** · `mastertools-frames` · Notes on framing, layout and crops.
- **Leadership** · `mastertools-leadership` · Leading other leaders.
- **Time log** · `mastertools-ledgers` · A running log of the time Claude saves, with a timing block in each script Claude writes.
- **Motion craft** · `mastertools-motion-craft` · Designing or reviewing motion.
- **Photoshop and Adobe plugins** · `mastertools-photoshop-uxp` · Photoshop scripts, and UXP plugins for Photoshop, InDesign and Premiere Pro.
- **Plan and review** · `mastertools-plan-review` · Plans pressure-tested, facts researched, and work audited before it counts as done. Suggested alongside the core.
- **Threads and handoff** · `mastertools-threads` · Long projects that run across sessions or accounts.
- **UI design** · `mastertools-ui-design` · App and web screens, judged against a taste profile that grows from picks over time.
- **Writing** · `mastertools-writing` · Copy that other people read.

## Profile

`profile.md` holds the few facts the core rules read at the start of every session: a name, pronouns, a tech level, banned words, and how finished files get handed over. Every field is optional.

The setup command writes it:

- `/mastertools-core:setup` asks five short questions (name, pronouns, tech level, banned words, how strict the rules should be), writes `profile.md` and shows what is now on.
- `/mastertools-core:setup add <preference>` adds one house rule, such as `add Use metric units.`
- `/mastertools-core:setup paste` prints a short version to paste into the instructions of the Claude chat apps.

The default house rules load at every session start even with no profile, and they are firm: questions as polls, a check before work counts as done, guards on files in use. With no file the rules speak of "the user". Setup lists every rule block that is on and can switch the strongest ones off.

Editing by hand works too. The file lives at `~/.claude/profile.md`, in the hidden .claude folder at the top of the home folder, and the core plugin's Profile setting can point to a different file. [profiles/EXAMPLE.md](profiles/EXAMPLE.md) shows every field. A short one:

```
name: Sam
pronouns: they/them/their
tech_level: Sam writes code daily; skip the basics.
banned_words: deep dive, circle back
```

## Needs and platform

Built and tested on macOS. The core hooks need Python 3 and `jq`; without `jq` the checkpoint hooks stay off with no notice: no checkpoint after a compaction, no warning when compaction is close, and no compaction guard. Some modules call more: `ffmpeg` for motion checks, `node` for the UI design checks, and numpy, OpenCV and Pillow for the frame tools.

On Windows, Claude Code runs hooks in PowerShell unless Git Bash is installed, and these hooks are written for a POSIX shell, so they are untested there (source: https://code.claude.com/docs/en/plugins-reference, "Quoting and path separators", accessed 2026-12-13).

`/mastertools-core:setup doctor` lists each missing tool with the command that installs it.

## Where data lives

Each skill keeps its own state in its own place, outside the plugin folder, so updates never touch it. Nothing moves for now; this list is the map for backups.

- `~/.claude/profile.md`: the profile (core). When `CLAUDE_CONFIG_DIR` is set, the profile sits in that folder instead.
- `~/.claude/overlays/<skill>/`: optional personal notes and examples that a skill reads first when present, such as `elevate`, `redshift` or `design-taste`.
- `~/.claude/motion-skills-local/`: optional private context for the motion and career skills.
- `~/.claude/build/`: lessons, preferred tools and a build log for `sequence` (core).
- `~/.claude/handoffs/`: handoff folders (threads), with `~/.claude/handoffs-private/` for notes that stay on one machine, settings in `~/.config/handoff/` and run stamps in `~/.cache/handoff/`.
- `~/.config/cg-knowledge/dir`: points to a knowledge card folder; without it the cards bundled with c4d-redshift are used.
- `~/.config/leadership-library/dir`: points to a leadership library; without it the bundled copy is used.
- `~/.config/mastertools/design-taste/`, or the folder named in `~/.config/mastertools/design-taste.dir`: the taste profile and picks (ui-design), with backups in `~/.config/mastertools/design-taste-backups/`.
- `~/.config/mastertools/prose-rules.txt`: optional word rules for the audit's prose check (plan-review).
- `.ledger/` inside each project: `time-savings.csv` (ledgers), `tighten-passes.csv` (writing) and `ledger.md` (plan-review).

## Checks

Every push runs the checks in `.github/workflows/checks.yml` on macOS and Linux. The same checks run locally from the repo folder:

```bash
python3 -I tools/run_tests.py                         # every test file, each in its own process
python3 -I tools/run_tests.py --list                  # what would run
python3 -I tools/lint_skill_adobe.py --strict plugins # skill headers
python3 -I tools/check_skill_refs.py                  # every plugin:skill reference resolves
python3 -I tools/check_cited_files.py                 # every file a skill cites exists
claude plugin validate --strict .                     # the marketplace; repeat for each plugins/*/ folder
```

The test rules (where a test goes, how it skips when a tool is missing) sit at the top of `tools/run_tests.py`.

## What's new

Every release is logged in [CHANGELOG.md](CHANGELOG.md), newest first, and as data in `releases.json`.

## Licence

MIT. Free to use, change and share, as long as the copyright line travels with every copy.

Copyright (c) 2026 Jo Lord

Full text in [LICENSE](LICENSE).
