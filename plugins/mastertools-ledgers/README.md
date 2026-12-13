# Master Tools Time Ledger

A time-savings ledger for Claude Code.

- **`timecard`** instruments scripts and workflows with a timekeeping block and keeps a persistent time-savings ledger. Benchmarks come from the person, actual time comes from timestamps, and time saved is computed in code.

**Needs:** Python 3 for `timelog.py` and the timing blocks (standard library only). The `mastertools-core` doctor lists whatever is missing.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-ledgers@mastertools-stable
```

MIT license.
