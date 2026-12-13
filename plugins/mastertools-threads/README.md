# Master Tools Threads and Handoff

Thread handoff and resume for Claude Code.

- **`handoff`** writes one folder per thread with a handoff, a short summary and a resume prompt, checks for live work a switch could lose, and rolls everything into one START-HERE page.
- **`handoff-resume`** reads that page and brings the threads back in a new session or account.

**Needs:** Python 3 for the scripts, and the Claude desktop app on macOS for the thread list.

Built for the Mac desktop app. The thread list reads the desktop app's session records on macOS (`~/Library/Application Support/Claude/claude-code-sessions`, see `skills/handoff/scripts/handoff_common.py`), so without that app the list is empty.

Three small processes start when a session starts, and one more after each turn. Each exits quietly when there is nothing to do (live test of the hook scripts in an empty home folder, Python 3.15.2, 2026-12-13).

Tests: `python3 -I -m unittest discover -s tests` from this folder. They run on a fake home folder and a fake handoff folder in temp dirs.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-threads@mastertools-stable
```

MIT license.
