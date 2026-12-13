# Master Tools motion craft

Motion critique and motion system design for Claude Code.

- **`motion-critique`** turns "feels slow" or "cheap" into a diagnosis with values: timing, easing, holds, spacing and read time. It reviews UI transitions, broadcast opens, logo stings, After Effects comps, Lottie and Rive files, and animation code.
  - `scripts/broadcast_check.py` screens rendered frames for safe areas, text hold time, flash, red flash, pattern and thin-line shimmer. It needs ffmpeg, and it is a screen, not a certified flash test.
  - `scripts/move_speed.py` checks a straight move for judder; `scripts/bezier_settle.py` shows how long an ease looks, against how long it is.
- **`motion-system-architect`** designs or audits a motion system: a thesis, 3 to 7 owned verbs, choreography, behavior cards, DTCG motion tokens, reduced-motion modes and governance.

**Needs:** Python 3 for the scripts, and ffmpeg with ffprobe for `broadcast_check.py`. The other scripts use the standard library only. The `mastertools-core` doctor lists whatever is missing.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-motion-craft@mastertools-stable
```

MIT license.
