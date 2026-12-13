#!/usr/bin/env python3
"""Lint SKILL.md headers for both Claude and Adobe's AI Assistant (AE / Premiere), which is stricter.

Usage:
    python3 -I tools/lint_skill_adobe.py [--strict] PATH [PATH ...]

Each PATH may be a skill folder (holding SKILL.md), a SKILL.md file, or any folder to search recursively
for SKILL.md files (for example `plugins`). Nothing is hard-coded: only the paths you pass are read.
Read-only: it never edits a file.

Rules checked (one FAIL line per broken skill, PASS otherwise; exit 1 if any skill fails):
  - the file starts with a `---` header block closed by `---`
  - no duplicate top-level keys in the header
  - `name` is the bare folder name: equal to the folder, [a-z0-9-], 1-64 characters, not quoted (Adobe)
  - `description` is present, non-empty and at most 1,024 characters once parsed (Claude)
  - `description` starts with a letter or number, or uses a `>` / `|` block (Adobe refuses a quoted value)

Warnings (printed as WARN; they fail the run only with --strict):
  - an unquoted one-line value that contains ": " or " #". Strict YAML parsers reject the first and cut the
    value at the second. Claude Code may still load it, but other loaders may not. Use a `>-` block instead.

Source for the Adobe rules: live test of the AE (Beta) 27.1 Assistant skill loader, 2026-12-08 (a quoted
description or a name that is not the bare folder name failed to load). Source for the 1,024 limit and the
name rule: Claude Agent Skills overview, "Field requirements",
https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview (accessed 2026-12-13).
"""
import os
import re
import sys

DESC_MAX = 1024
NAME_RE = re.compile(r"[a-z0-9-]{1,64}")
KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:\s+(.*))?$")


def find_skill_files(paths):
    """Yield (skill_md_path, error) for every path argument, expanding folders."""
    for p in paths:
        if os.path.isfile(p):
            yield p, None
        elif os.path.isfile(os.path.join(p, "SKILL.md")):
            yield os.path.join(p, "SKILL.md"), None
        elif os.path.isdir(p):
            found = False
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                if "SKILL.md" in files:
                    found = True
                    yield os.path.join(root, "SKILL.md"), None
            if not found:
                yield p, "no SKILL.md found under this path"
        else:
            yield p, "path does not exist"


def parse_header(text):
    """Return (fields, raw_first_values, duplicates) or None if there is no --- header."""
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None
    fields, raw, dups, order = {}, {}, [], []
    cur = None
    for line in lines[1:end]:
        m = KEY_RE.match(line)
        if m and not line.startswith((" ", "\t")):
            cur = m.group(1)
            if cur in raw:
                dups.append(cur)
            raw[cur] = (m.group(2) or "").rstrip()
            fields[cur] = []
            order.append(cur)
        elif cur is not None:
            fields[cur].append(line)
    values = {k: scalar(raw[k], fields[k]) for k in raw}
    return values, raw, dups


def scalar(first, cont):
    """Best-effort YAML scalar value for the subset skill headers use."""
    if first[:1] in (">", "|"):
        body = [l.strip() for l in cont]
        if first[0] == "|":
            return "\n".join(body).strip("\n")
        out, para = [], []
        for l in body:  # folded: lines join with spaces, blank lines become newlines
            if l:
                para.append(l)
            else:
                out.append(" ".join(para))
                para = []
        out.append(" ".join(para))
        return "\n".join(out).strip()
    if first.startswith('"'):
        s = " ".join([first] + [l.strip() for l in cont])
        s = s[1:s.rfind('"')] if s.rfind('"') > 0 else s[1:]
        return re.sub(r'\\(.)', r'\1', s)
    if first.startswith("'"):
        s = " ".join([first] + [l.strip() for l in cont])
        s = s[1:s.rfind("'")] if s.rfind("'") > 0 else s[1:]
        return s.replace("''", "'")
    return " ".join([first] + [l.strip() for l in cont if l.strip()]).strip()


def lint(skill_md):
    folder = os.path.basename(os.path.dirname(os.path.abspath(skill_md)))
    try:
        with open(skill_md, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        return folder, ["cannot read SKILL.md: %s" % exc], None, []
    parsed = parse_header(text)
    if parsed is None:
        return folder, ["no --- header block at the top"], None, []
    values, raw, dups = parsed
    errs = ["duplicate key: %s" % k for k in dups]
    raw_name = raw.get("name", "")
    name = values.get("name", "")
    if raw_name[:1] in ('"', "'"):
        errs.append("name is quoted; use the bare folder name")
    if name != folder:
        errs.append("name %r must equal the folder name %r" % (name, folder))
    if not NAME_RE.fullmatch(name or ""):
        errs.append("name: lowercase letters, numbers and hyphens only, 1-64 characters")
    raw_desc = raw.get("description")
    desc = values.get("description", "")
    if raw_desc is None:
        errs.append("no description")
    else:
        if not desc.strip():
            errs.append("description is empty")
        if len(desc) > DESC_MAX:
            errs.append("description is %d characters (max %d)" % (len(desc), DESC_MAX))
        if not re.match(r"[A-Za-z0-9>|]", raw_desc):
            errs.append("description must start with a letter or number, or use a >- block (Adobe refuses a quoted value)")
    warns = []
    for key in ("name", "description"):
        r = raw.get(key) or ""
        if r and r[0] not in "\"'>|" and (": " in r or " #" in r):
            warns.append("%s is a plain one-line value containing ': ' or ' #'; strict YAML loaders reject or cut it, use a >- block" % key)
    return folder, errs, len(desc), warns


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if argv else 2
    strict = "--strict" in argv
    argv = [a for a in argv if a != "--strict"]
    if not argv:
        print(__doc__.strip())
        return 2
    bad = total = warned = 0
    for path, err in find_skill_files(argv):
        total += 1
        if err:
            print("FAIL %s: %s" % (path, err))
            bad += 1
            continue
        folder, errs, n, warns = lint(path)
        if warns:
            warned += 1
            print("WARN %s (%s): %s" % (folder, path, "; ".join(warns)))
            if strict:
                errs = errs + warns
        if errs:
            print("FAIL %s (%s): %s" % (folder, path, "; ".join(errs)))
            bad += 1
        else:
            print("PASS %s (description %d chars)" % (folder, n))
    print("%d checked, %d passed, %d failed, %d with warnings%s" % (total, total - bad, bad, warned, " (strict)" if strict else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
