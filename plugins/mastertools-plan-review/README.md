# Master Tools Plan and Review

Plan, audit and research skills for Claude Code.

- **`challenger`** pressure-tests a plan before work starts.
- **`shakedown`** audits a finished build or deliverable and ranks findings by severity.
- **`scout`** gathers evidence on what is true now, with sources.

**Needs:** Python 3 for the prose check `shakedown` runs on its reports (standard library only). Without Python the skills still run, and the report is checked by hand against the same rules. The `mastertools-core` doctor lists whatever is missing.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-plan-review@mastertools-stable
```

MIT license.
