# Master Tools Claude API Developer

Claude API tooling for developers.

- **`prompt-cache-audit`** reviews every Claude API call site in a project and returns a verdict for each. It adds `cache_control` only where the evidence supports it, then checks that caching works. "Don't cache this" counts as a normal result.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-developer@mastertools-stable
```

MIT license.
