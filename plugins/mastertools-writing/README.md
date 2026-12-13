# Master Tools Writing

Copywriting and prose polish for Claude Code.

- **`copywriting`** writes and critiques campaign concepts, taglines, headlines, scripts, landing pages, emails and microcopy.
  - `scripts/check_copy.py` flags hype words, corporate filler, AI-sounding phrases, ad-speak, passive voice and weak calls to action. It catches what good copy never contains; it can't judge whether copy is good.
- **`tighten`** is a polish pass for existing prose. It scores the text, fixes the weakest dimensions, and can run repeatedly on one piece.
  - `scripts/tighten.py` counts the measurable half of the score (sentence length, hedges, filler, em dashes, banned words) and keeps a pass ledger in the project's `.ledger/` folder.

`tighten` works with no setup: install the plugin, paste a draft, and ask Claude to tighten it.

**Needs:** Python 3 for the two check scripts, `check_copy.py` and `tighten.py`. Both use the standard library only.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-writing@mastertools-stable
```

MIT license.
