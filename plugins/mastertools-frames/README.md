# Master Tools Frames

Composition notes for frames and layouts in Claude Code.

- **`composition`** gives notes on how a frame, image or layout is built: focal point, hierarchy, balance, value, lines, depth and negative space. It compares versions, plans crops and reframes across aspect ratios, and places titles, logos and score bugs.

**Needs:** Python 3 with numpy, OpenCV and Pillow for the measuring and fix scripts. On macOS with the Xcode Command Line Tools (`swiftc`), look.py also uses Apple Vision; without them, and on other systems, it falls back to OpenCV. Without the Python modules the skill still gives notes by eye, with lower confidence. The `mastertools-core` doctor lists whatever is missing.

**Size:** about 19 MB installed, mostly reference images (measured with `du -sh`, 2026-12-13).

## Install

Needs `mastertools-core`:

```bash
claude plugin marketplace add jolordpro/mastertools
claude plugin install mastertools-core@mastertools-stable
claude plugin install mastertools-frames@mastertools-stable
```

MIT license.
