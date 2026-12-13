#!/usr/bin/env python3
"""Check that every <plugin>:<skill> reference in a Master Tools checkout resolves.

Usage: python3 -I tools/check_skill_refs.py [repo-root]

With no argument the root is the repo that holds this script (the parent of tools/), so CI can call it bare.

A reference counts when its plugin part is a real plugin name (mastertools-*) or the short
name of one (frames, after-effects, ...): short forms are always reported, because the
installed name carries the mastertools- prefix. The name part resolves if the plugin has
skills/<name>/SKILL.md, agents/<name>.md or commands/<name>.md.
Text files only; knowledge cards are skipped (their ids are not skill references).
Exit 0 when everything resolves, 1 otherwise, 2 when the root has no plugins/ folder.
"""
import json
import os
import re
import sys

DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ROOT)
pdir = os.path.join(root, "plugins")
if not os.path.isdir(pdir):
    print("no plugins/ folder under %s" % root)
    sys.exit(2)

plugins = {}  # full name -> set of resolvable names
for d in sorted(os.listdir(pdir)):
    pj = os.path.join(pdir, d, ".claude-plugin", "plugin.json")
    if not os.path.isfile(pj):
        continue
    name = json.load(open(pj, encoding="utf-8")).get("name", d)
    names = set()
    sk = os.path.join(pdir, d, "skills")
    if os.path.isdir(sk):
        names |= {s for s in os.listdir(sk) if os.path.isfile(os.path.join(sk, s, "SKILL.md"))}
    for sub in ("agents", "commands"):
        p = os.path.join(pdir, d, sub)
        if os.path.isdir(p):
            names |= {f[:-3] for f in os.listdir(p) if f.endswith(".md")}
    plugins[name] = names

short = {n[len("mastertools-"):]: n for n in plugins if n.startswith("mastertools-")}
prefixes = sorted(set(plugins) | set(short), key=len, reverse=True)
ref = re.compile(r"(?<![\w./-])(" + "|".join(map(re.escape, prefixes)) + r"):([a-z][a-z0-9-]*[a-z0-9])")

checked, bad = 0, []
for dp, dns, fns in os.walk(root):
    dns[:] = [d for d in dns if d not in (".git", "node_modules", "__pycache__") and not (d == "cards" and dp.endswith("knowledge"))]
    for fn in fns:
        if not fn.endswith((".md", ".json", ".sh", ".py", ".txt", ".yml", ".yaml")):
            continue
        path = os.path.join(dp, fn)
        try:
            text = open(path, encoding="utf-8").read()
        except (UnicodeDecodeError, OSError):
            continue
        for ln, line in enumerate(text.splitlines(), 1):
            for m in ref.finditer(line):
                plug, skill = m.group(1), m.group(2)
                checked += 1
                rel = os.path.relpath(path, root)
                if plug in short and plug not in plugins:
                    bad.append(f"{rel}:{ln}: {plug}:{skill} uses the short plugin name; installed name is {short[plug]}:{skill}")
                elif skill not in plugins[plug]:
                    bad.append(f"{rel}:{ln}: {plug}:{skill} - no skill, agent or command '{skill}' in {plug}")

print(f"{len(plugins)} plugins, {checked} plugin:name references checked, {len(bad)} unresolved")
for b in bad:
    print("  " + b)
sys.exit(1 if bad else 0)
