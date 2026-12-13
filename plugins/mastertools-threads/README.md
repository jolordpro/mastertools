# Master Tools Threads and Handoff

Thread handoff and resume for Claude Code.

- **`handoff`** writes one folder per thread with a handoff, a short summary and a resume prompt, checks for live work a switch could lose, and rolls everything into one START-HERE page.
- **`handoff-resume`** reads that page and brings the threads back in a new session or account.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-threads@mastertools-stable
```

MIT license.
