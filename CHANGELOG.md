# Changelog

Every Master Tools release, newest first. The same log as data: `releases.json`.

## 2026-12-15 · What turns motion blur on, and an optional card check

- Redshift: the ledger now says what turns motion blur on in Cinema 4D 2027. The camera's own Motion Blur mode beats the render-settings switch, so an Override camera still blurs with render-settings blur off; to render a frame with no blur, set the camera to Off.
- Knowledge: `kb.py check` can also check each card's `feeds:` line against a list of allowed names. It is off unless a base has a `feeds_allowed.txt`, so the bundled cards behave as before.

Versions: c4d-redshift 0.1.11 → 0.1.12

## 2026-12-13 · Broadcast check reads EXR on newer ffmpeg

- Motion critique: on ffmpeg builds whose EXR decoder no longer has apply_trc, the broadcast check now encodes linear EXR frames with the sRGB curve through a lookup table, instead of stopping, and says so in its report. On ffmpeg 8.1.2 a test ramp gave identical 8-bit values either way.

Versions: motion-craft 0.1.12 → 0.1.13

## 2026-12-13 · Linux fixes and OpenCV 5 support

- Core: on Linux the compaction guard now reads file times correctly, so a recent "Safe to compact: no" holds off automatic compaction there too.
- Threads: on Linux, which reuses file numbers at once, the account-switch lock no longer mistakes a fresh lock for a stale one and deletes it.
- Cinema 4D: post-composite plate analysis now runs on OpenCV builds without the HOG people detector (OpenCV 5.1 among them) and skips only that step.
- Motion critique: the broadcast check now stops with a plain message when ffmpeg's EXR decoder has no apply_trc option (newer builds), instead of a bare read error, and names ffprobe's own error when it can't read an input.
- The GitHub check now passes on macOS and Linux.

Versions: c4d-redshift 0.1.10 → 0.1.11, core 0.1.9 → 0.1.10, motion-craft 0.1.11 → 0.1.12, threads 0.1.7 → 0.1.8

## 2026-12-13 · Guided setup, a doctor for missing tools, and tests across the toolkit

- Core: `/mastertools-core:setup` writes a profile from five short questions; `setup add` adds a house rule later, `setup paste` prints a short version for the Claude chat apps, and the default rules still load with no profile.
- Core: `setup doctor` checks Python, bash, jq, ffmpeg, Node, numpy, OpenCV and Pillow, and prints an install command for anything missing (Homebrew on macOS, apt on Debian or Ubuntu). Each plugin README now has a Needs line.
- Core: an optional review gate holds render commands after an /elevate or /motion-critique ask until that skill's notes are written. It stays off unless the profile turns it on.
- Core: model routing now picks by role (the strongest model for judgment and gates, a lighter one for legwork), and most capability facts were rechecked against the official help and docs pages, with the rest marked unverified.
- Cinema 4D: a new teardown skill measures how a finished scene was built, through a read-only readout, draft probes and labelled recipes. Its draft renders have not yet run inside c4dpy.
- Knowledge: private card folders can now sit beside the bundled cards, and two new cards cover the EXtractoR saved preset and a quadratic ease-out stop.
- 13 of the 14 plugins now ship tests; `tools/run_tests.py` runs them all, and a GitHub check is set up for macOS and Linux.
- Repo checks now fail on a skill reference or a cited file that doesn't resolve.
- Skills now run their bundled scripts from the plugin's own folder, so the commands work wherever the plugin is installed.
- Plan review: challenger is over 40 percent shorter, with the detail moved into reference files, and scout now grades every outside claim before using it.
- Developer: prompt-caching prices are re-dated, including the lower cached-read rates on the newest models.

Versions: after-effects 0.1.7 → 0.1.8, c4d-redshift 0.1.9 → 0.1.10, career 0.1.5 → 0.1.6, core 0.1.8 → 0.1.9, developer 0.1.3 → 0.1.4, frames 0.1.5 → 0.1.6, leadership 0.1.3 → 0.1.4, ledgers 0.1.3 → 0.1.4, motion-craft 0.1.10 → 0.1.11, photoshop-uxp 0.1.4 → 0.1.5, plan-review 0.1.7 → 0.1.8, threads 0.1.6 → 0.1.7, ui-design 0.1.6 → 0.1.7, writing 0.1.6 → 0.1.7

## 2026-12-13 · After Effects facts brought current, clearer plugin listings, cleaner first run

- After Effects: UXP is in public beta in After Effects Beta, so the skill offers it for Beta prototypes only; version facts, CEP end dates and file-copy behaviour are corrected and scoped to the version tested.
- After Effects: the track-matte check now looks at every layer that can use a matte, not one neighbour, so cleanup scripts keep live mattes (reviewed, not yet run in After Effects).
- After Effects: new guidance, from field failure reports, covers batch renders that stop mid-way and panels whose interface update needs a newer engine than the installed panel has.
- After Effects: a new pre-release reference covers AE's AI Assistant, Assistant skills and the built-in MCP server, dated December 2026 with a recheck due by March 2027.
- After Effects: a live test in After Effects Beta found that `#targetengine` does not separate scripts run through AppleScript DoScriptFile, so the guide now says to namespace their globals instead.
- Every plugin now has a README, a plain description, keywords and a display name.
- The core start note about the main model now follows the profile's main_model setting and stays quiet without one.
- Skill-to-skill references now use full plugin names, so all 44 resolve; three wrong names are fixed.
- Cinema 4D: ten new knowledge cards on traps in scripted scenes, from live tests in Cinema 4D 2027.
- Cinema 4D and Redshift: the Redshift skill now loads for any Redshift user, not only broadcast work, and the post-composite description is shorter.
- Motion: easing and token facts updated to current Material, Rive, MDN and WebKit pages.
- Three skill headers (motion system architect, design taste, copywriting) now meet the header rules Adobe's AI Assistant enforces.
- Leadership: the leadership coach now names the copy of its library that ships with the plugin.
- New repo check: tools/lint_skill_adobe.py checks skill headers and description length.

Versions: after-effects 0.1.6 → 0.1.7, c4d-redshift 0.1.8 → 0.1.9, career 0.1.4 → 0.1.5, core 0.1.7 → 0.1.8, developer 0.1.2 → 0.1.3, frames 0.1.4 → 0.1.5, leadership 0.1.2 → 0.1.3, ledgers 0.1.2 → 0.1.3, motion-craft 0.1.9 → 0.1.10, photoshop-uxp 0.1.3 → 0.1.4, plan-review 0.1.6 → 0.1.7, threads 0.1.5 → 0.1.6, ui-design 0.1.5 → 0.1.6, writing 0.1.5 → 0.1.6

## 2026-12-09 · READMEs and fuller descriptions for core and motion craft

- Core and motion craft each get a README: what is inside, what it needs and how to install it.
- Clearer descriptions, keywords and categories for both, in the plugin list and the marketplace.
- The example profile the core points to is now in the repo: profiles/EXAMPLE.md.

Versions: core 0.1.6 → 0.1.7, motion-craft 0.1.8 → 0.1.9

## 2026-12-09 · Broadcast check for motion critique

- Motion critique gains a broadcast check. Run on rendered frames, it marks safe areas, text hold time, flash, red flash, pattern and thin-line shimmer pass, fail or not run, and reports scroll speed as advice. It screens; it is not a certified flash test.
- New reference: broadcast thresholds, with a source for each standards-based number and the judgement calls marked.
- Read time counts every word on screen against 160 words per minute, with a 1-second floor.
- Photoshop UXP examples and a few knowledge tags use neutral names.

Versions: c4d-redshift 0.1.7 → 0.1.8, frames 0.1.3 → 0.1.4, motion-craft 0.1.7 → 0.1.8, photoshop-uxp 0.1.2 → 0.1.3

## 2026-12-07 · Refined working preferences and craft lessons

- Working rules gain refined preferences: ask by the cost of a wrong guess, show drafts before polls, keep work out of temp folders, send deletes to a holding place first, restart only on an explicit word, leave in-use work alone.
- New reference: Redshift render operations.
- New reference: look calls for the elevate pass.
- New reference: sound design for motion critique.
- After Effects notes gain confirmed gotchas, with project names removed.
- Profiles can override each newer rule with a named block; without one, the default wording applies.

Versions: after-effects 0.1.5 → 0.1.6, c4d-redshift 0.1.6 → 0.1.7, core 0.1.4 → 0.1.6, motion-craft 0.1.6 → 0.1.7, plan-review 0.1.5 → 0.1.6, ui-design 0.1.4 → 0.1.5, writing 0.1.4 → 0.1.5

## 2026-12-04 · Cinema 4D camera moves

- New Cinema 4D camera moves guide.
- Resumed threads read the newest notes first.
- The account-switch notice starts the threads marked to keep.

Versions: c4d-redshift 0.1.5 → 0.1.6, motion-craft 0.1.5 → 0.1.6, threads 0.1.4 → 0.1.5

## 2026-12-04 · Skill refresh and shorter working rules

- Refreshed skills: handoff, After Effects, elevate, motion critique and compositing.
- Shorter always-on working rules.

Versions: after-effects 0.1.4 → 0.1.5, c4d-redshift 0.1.4 → 0.1.5, core 0.1.3 → 0.1.4, motion-craft 0.1.4 → 0.1.5, plan-review 0.1.4 → 0.1.5, threads 0.1.3 → 0.1.4, ui-design 0.1.3 → 0.1.4, writing 0.1.3 → 0.1.4

## 2026-11-09 · After Effects speed triage, elevate rounds, Redshift finals card

- After Effects speed triage for slow projects.
- Elevate runs in rounds.
- Redshift settings card before final renders.
- Challenger and motion system skills refreshed.
- Motion critique gains a fix-round mode.
- Career: posted salary bands for named employers removed.

Versions: after-effects 0.1.3 → 0.1.4, c4d-redshift 0.1.3 → 0.1.4, career 0.1.3 → 0.1.4, core 0.1.2 → 0.1.3, motion-craft 0.1.2 → 0.1.4, plan-review 0.1.3 → 0.1.4, threads 0.1.2 → 0.1.3, writing 0.1.2 → 0.1.3

## 2026-11-03 · First public release

- 14 plugins under the Master Tools name: a core of working rules and model routing, plus modules for After Effects, Cinema 4D and Redshift, motion, frames, Photoshop UXP, UI design, writing, planning and review, threads, ledgers, career, leadership and developer work.
- MIT licence in every plugin.
- README with install steps.
