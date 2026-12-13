# Master Tools Leadership

Leadership coaching and diagnostics for Claude Code.

- **`leadership-coach`** helps a leader of leaders diagnose a real situation and act on it.
- **`capacity-audit`** separates a capacity problem from a capability problem.
- **`cascade-diagnostic`** checks the health of a leadership cascade.
- **`containment-decision`** weighs containment against recovery for a toxic high performer.
- **`judgment-drift-check`** looks for decisions drifting toward AI recommendations.
- The skills draw on a bundled leadership library.

## The bundled library

The `library/` folder holds 27 files: a start page, 10 more control documents (taxonomy and controlled vocabulary, coach operating manual, master index and reading paths, retrieval playbook, contradiction and evidence log, onboarding reading paths, golden questions and retrieval tests, hardening addenda, packaging notes, and a short guide for Claude), the library's own `CLAUDE.md` rules, project instructions and a `MANIFEST.json`.

Its 13 topic pages cover systems thinking, the observation-to-coaching bridge and cascade health, psychological safety, capacity for complexity, resilience and energy, AI transformation leadership, toxic high performers, sponsorship, generativity and wisdom transfer, leadership pipeline passages, people-leader role redesign, board fluency and governance, and cultural intelligence. Claims carry evidence ratings, and known contradictions are logged rather than smoothed over.

The skills use the bundled copy unless `$LEADERSHIP_LIBRARY_DIR` or `~/.config/leadership-library/dir` names another copy. `library.py check` confirms every section pointer in the five skills still lands on a real heading.

**Needs:** Python 3 for `library.py` (standard library only). The `mastertools-core` doctor lists whatever is missing.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-leadership@mastertools-stable
```

MIT license.
