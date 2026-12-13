# Master Tools After Effects

After Effects scripting and tooling for Claude Code.

- **`after-effects-engineering`** builds, fixes and modernizes After Effects tools: ExtendScript, ScriptUI panels, CEP extensions and expressions, plus render-queue and project-audit work. It also covers speed triage for projects whose previews or renders crawl.

Needs: After Effects on macOS (the runner drives it with AppleScript), Python 3, and Node for the syntax checks (the runner's ES3 lint and `qc.sh`). Built and tested on macOS; `/mastertools-core:setup doctor` reports a missing Node.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-after-effects@mastertools-stable
```

MIT license.
