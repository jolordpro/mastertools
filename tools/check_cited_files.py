#!/usr/bin/env python3
"""Check that every file a skill cites by relative path exists.

Usage: python3 -I tools/check_cited_files.py [repo-root]

With no argument the root is the repo that holds this script (the parent of tools/).

Read: every SKILL.md under the root, and every .md under that skill's references/ folder.
Cited: a path inside `backticks` or a Markdown link target ](...) that starts with
references/, scripts/, assets/, examples/, evals/ or templates/ (resolved against the skill
folder, or the citing file's own folder), or with ${CLAUDE_PLUGIN_ROOT}/ (resolved against the
plugin root: the nearest folder above the skill that holds .claude-plugin/plugin.json). When the
same line names another skill (`elevate`, `mastertools-c4d-redshift:post-composite`), a relative
path may also resolve in that skill's folder, so "`elevate`'s `references/x.md`" counts. Inside ``` fenced blocks only the
${CLAUDE_PLUGIN_ROOT}/ form counts, since bare relative paths there are often illustrations.

Skipped: a bare folder name alone (`scripts/`), URLs, paths holding a <placeholder> or an ellipsis, globs (* ? [ ] { }), and anything
under knowledge/cards/ (card ids are not file paths). A trailing :line or #anchor is dropped.

Prints `path:line: missing <cited path>` for each miss and a count line.
Exit 0 when every cited file exists, 1 otherwise.
"""
import os
import re
import sys

DEFAULT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIXES = ("references/", "scripts/", "assets/", "examples/", "evals/", "templates/")
VAR = "${CLAUDE_PLUGIN_ROOT}/"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
TICK = re.compile(r"`([^`]+)`")
LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
GLOB = set("*?[]{}")


def plugin_root(skill_dir):
    d = skill_dir
    while True:
        if os.path.isfile(os.path.join(d, ".claude-plugin", "plugin.json")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    up = os.path.dirname(skill_dir)  # fallback: the folder above skills/
    return os.path.dirname(up) if os.path.basename(up) == "skills" else up


def clean(tok):
    tok = tok.strip().strip("\"'")
    tok = tok.rstrip(".,;:)")
    tok = re.sub(r"#.*$", "", tok)
    tok = re.sub(r":\d+(-\d+)?$", "", tok)
    return tok


def skippable(tok):
    return ("://" in tok or "<" in tok or ">" in tok or "…" in tok or "..." in tok
            or any(c in GLOB for c in tok) or "knowledge/cards" in tok)


def candidates(line, fenced):
    """Yield path strings cited on one line."""
    spans = [line] if fenced else [m.group(1) for m in TICK.finditer(line)] + [m.group(1) for m in LINK.finditer(line)]
    for span in spans:
        for tok in re.split(r"[\s=]+", span):
            tok = clean(tok)
            if not tok or tok in PREFIXES or skippable(tok.replace(VAR, "", 1)):
                continue
            if tok.startswith(VAR):
                yield tok
            elif not fenced and tok.startswith(PREFIXES):
                yield tok


def named_skills(line, skills):
    """Skill folders named on this line, as `name` or `plugin:name`."""
    out = []
    for m in TICK.finditer(line):
        name = m.group(1).strip().split(":")[-1]
        out += skills.get(name, [])
    return out


def check_file(md, skill_dir, proot, root, skills, seen):
    misses = []
    try:
        lines = open(md, encoding="utf-8").read().splitlines()
    except (OSError, UnicodeDecodeError):
        return misses
    fenced = False
    for ln, line in enumerate(lines, 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        for tok in candidates(line, fenced):
            seen[0] += 1
            if tok.startswith(VAR):
                bases, rel = [proot], tok[len(VAR):]
            else:
                bases, rel = [skill_dir, os.path.dirname(md)] + named_skills(line, skills), tok
            if not any(os.path.exists(os.path.join(b, rel)) for b in bases):
                misses.append("%s:%d: missing %s" % (os.path.relpath(md, root), ln, tok))
    return misses


def skill_dirs(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not (d == "cards" and os.path.basename(dp) == "knowledge"))
        if "SKILL.md" in fns:
            yield dp


def main(argv):
    root = os.path.abspath(argv[0] if argv else DEFAULT_ROOT)
    if not os.path.isdir(root):
        print("not a folder: %s" % root)
        return 2
    misses, files, seen = [], 0, [0]
    all_skills = list(skill_dirs(root))
    skills = {}
    for sd in all_skills:
        skills.setdefault(os.path.basename(sd), []).append(sd)
    for sd in all_skills:
        proot = plugin_root(sd)
        mds = [os.path.join(sd, "SKILL.md")]
        ref = os.path.join(sd, "references")
        for dp, dns, fns in os.walk(ref):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            mds += [os.path.join(dp, f) for f in sorted(fns) if f.endswith(".md")]
        for md in mds:
            files += 1
            misses += check_file(md, sd, proot, root, skills, seen)
    for m in misses:
        print(m)
    if files == 0:
        print("no SKILL.md found under %s" % root)
        return 2
    print("%d files read, %d cited paths checked, %d missing" % (files, seen[0], len(misses)))
    return 1 if misses else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
