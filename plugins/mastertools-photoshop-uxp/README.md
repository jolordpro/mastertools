# Master Tools Photoshop and UXP

Photoshop scripting and Adobe UXP plugin work for Claude Code.

- **`photoshop-scripting`** is an engineering reference for automating and extending Photoshop: UXP, batchPlay, ExtendScript, CEP migration, packaging and external drivers.
- **`adobe-uxp`** covers building, packaging, installing and verifying UXP plugins for Photoshop, InDesign and Premiere Pro.

**Needs:** Python 3 for the scripts. `uxp_build.py --install` also needs the Creative Cloud desktop app on macOS, which supplies Adobe's plugin installer (UPIA); without it, the script still builds the `.ccx` packages in `dist/`.

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-photoshop-uxp@mastertools-stable
```

MIT license.
