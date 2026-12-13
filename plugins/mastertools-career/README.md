# Master Tools Career

Career support for motion designers in Claude Code.

- **`motion-design-career-strategist`** works from live job postings and the person's own records to plan a search: targets, outreach, interview and portfolio-panel prep.
- **`motion-evidence-audit`** checks a portfolio, case study, resume bullet or LinkedIn section against Staff and Principal hiring standards, then lists the missing evidence and fixes.

**Needs:** Python 3 for the strategist's scripts (standard library only). `scan_postings.py` reads public job-board APIs over the network; `funnel.py` and `warm_paths.py` work offline on the person's own CSV files. The `mastertools-core` doctor lists whatever is missing.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-career@mastertools-stable
```

MIT license.
