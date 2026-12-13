# Master Tools Cinema 4D and Redshift

Cinema 4D and Redshift work for Claude Code.

- **`redshift`** covers render settings, noise, fireflies, glass and render-time triage.
- **`elevate`** diagnoses a near-finished shot from rendered frames and ranks polish ideas.
- **`post-composite`** measures a live-action plate and writes a plan for compositing CG into it in After Effects.
- **`teardown`** measures how a finished scene was built (a read-only readout, draft probes and labelled recipes), so a new build can borrow its language. New in this release: its draft renders have not yet run inside c4dpy, so treat them as untested.
- **`cg-knowledge`** searches a local base of checked, dated, sourced cards. It can also search private card folders kept outside the repo.

**Needs:** Cinema 4D's `c4dpy` for the `elevate` readout and for `teardown`. Python 3 with numpy and OpenCV, plus ffmpeg, for `post-composite`. Pillow for the `elevate` frame prep and the `teardown` boards; numpy and OpenCV as well for the `elevate` hue check (`set_hue.py`). Without them, `elevate` still reads attached frames by eye, with lower confidence.

**Size:** about 18 MB and 4,086 files installed, mostly knowledge cards (measured with `du -sh` and `find | wc -l`, 2026-12-13).

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-c4d-redshift@mastertools-stable
```

MIT license.
