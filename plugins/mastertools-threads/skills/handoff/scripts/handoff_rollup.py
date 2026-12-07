#!/usr/bin/env python3
"""Build START-HERE.md in the handoff folder: red flags first, then every thread as a tree, then open decisions.

Usage: handoff_rollup.py [handoff folder]
       handoff_rollup.py --help               print this and exit, writing nothing
       handoff_rollup.py --print-dir          print the handoff folder and exit
       handoff_rollup.py --unresumed          list folders with a handoff, summary, auto-backup or pointer and no
                                              RESUMED.md line, with what each holds, and exit

The folder, first match wins: the argument, $HANDOFF_DIR, the path written in
~/.config/handoff/dir, the folder this script sits in if it holds INDEX.md, ~/.claude/handoffs.

Threads come from folders holding a .thread-id file (HANDOFF.md, SUMMARY.md, AUTO-DIGEST.md or POINTER.md
inside). The tree comes from the desktop app's session records, falling back to folder nesting.
Older single-file handoffs listed in INDEX.md are shown at the end. Safe to rerun; it only rewrites START-HERE.md.

Red flags come from the newest of the folder's last CHANGELOG entry and its SUMMARY.md (one-line
`Red flags: 🔴 a 🔴 b` included). A flag naming a pid or a lock file is re-checked: a dead one is tagged
"(pid gone, checked <time>)" and keeps its level, unless the flag says it is running now; then it moves to
"Checked and gone". A thread whose transcript moved on after its last handoff write, or whose CHANGELOG is newer
than its SUMMARY.md, gets a 🔴 of its own; a CHANGELOG newer than RESUME-PROMPT.md gets a 🟠.
A flag that a later session found superseded is retired, not deleted: either the flag line itself carries
`[retired <date>: <why>]`, or the folder's RETIRED-FLAGS.md has a line `- <date> · <words the flag contains> ·
<why, and who>`. Retired flags move to "Retired (no action)" with their reason, so nobody re-does settled work.
A CHANGELOG line `- SUPERSEDES <YYYY-MM-DD HH:MM> "<words from the old line>": <the line that replaces it>` retires
every flag and next line holding those words, with the new line as the reason, so a stale flag stops coming back.
It retires only flags first seen before its date; START-HERE keeps each flag's first-seen time as a hashed key.
A fenced or private folder is checked by dates only: a file its local RESUME.md names (the transcript, the checkpoint)
that is newer than its last handoff write (HANDOFF.md or CHANGELOG.md in the folder RESUME.md names, or the shared
SUMMARY.md) gets a 🔴. A thread with none of those files yet gets no such flag. Nothing in those files is read.
A fenced or private thread is listed by its id only, and START-HERE never holds a fence word.
Its flag, next and decision lines are never copied either: a flag shows as its level and where to read it.
Red flags new since the last START-HERE are listed under "New since the last roll-up", by thread, and printed.
START-HERE passes through the secret redactor.
"""
import glob, hashlib, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handoff_common import (HIDDEN_NAME, changelog, fenced, find_transcript, folder_hidden, handoff_dir, hidden_title,  # noqa: E402
                            hide_words, id_folders, load_threads, other_host, private, private_key, redact, resume_file,
                            thread_folders, thread_tier)

KNOWN = {"--print-dir", "--unresumed", "--help", "-h"}
if "--help" in sys.argv or "-h" in sys.argv:
    print(__doc__.strip())
    sys.exit(0)
unknown = [a for a in sys.argv[1:] if a.startswith("-") and a not in KNOWN]
if unknown:  # checked before anything is written, so a mistyped flag never rewrites START-HERE.md
    sys.exit(f"Unknown option {unknown[0]}. Options: --print-dir, --unresumed, --help. Nothing was written.")
args = [a for a in sys.argv[1:] if not a.startswith("-")]
root = handoff_dir(args[0] if args else None)
if "--print-dir" in sys.argv:
    print(root)
    sys.exit(0)
if not os.path.isdir(root):
    sys.exit(f"No handoff folder at {root}")
NOW = time.time()
CHECKED = time.strftime("%H:%M")
FLAGS_LINE = re.compile(r"^\s*[-*]?\s*\**red flags?\**\s*:\**\s*(.*)$", re.I)
PID = re.compile(r"\bpids?\s*:?\s*#?(\d{2,7})\b", re.I)
LOCK = re.compile(r"`?((?:/|~/)[^\s`]*?(?:\.lock|\.pid|LOCK)[^\s`]*)`?")


def parse_flags(text):
    """🔴 lines, including one-line `Red flags: 🔴 a 🔴 b` (split into one flag each)."""
    out = []
    for line in text.splitlines():
        s = line.strip()
        m = FLAGS_LINE.match(s)
        body = m.group(1) if m else (s[2:].strip() if s.startswith("- 🔴") else s if s.startswith("🔴") else "")
        if "🔴" not in body:
            continue
        out += ["🔴 " + part.strip(" ;,·-") for part in body.split("🔴")[1:] if part.strip(" ;,·-")]
    return out


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


RUNNING_NOW = re.compile(r"\b(running|live|rendering|still up|is up|alive|listening|serving|held|locked)\b", re.I)


def recheck(flag):
    """A flag naming a pid or lock file that no longer exists is tagged "(pid gone, checked <time>)" and keeps its level.
    Only a flag that says the process is running now (or the lock held) moves to "Checked and gone"."""
    pids = [int(p) for p in PID.findall(flag)]
    locks = [os.path.expanduser(l) for l in LOCK.findall(flag)]
    if not pids and not locks:
        return flag, True
    if any(alive(p) for p in pids) or any(os.path.exists(l) for l in locks):
        return flag, True
    tag = f" ({'pid' if pids else 'lock'} gone, checked {CHECKED})"
    if RUNNING_NOW.search(flag):
        return "⚪" + flag[1:] + tag, False
    return flag + tag, True


INLINE_RETIRED = re.compile(r"\[retired\b[^\]]*\]", re.I)


STANDING = re.compile(r"\b(never|do not|don't|must not|unsafe)\b", re.I)
RULE_LINE = re.compile(r"^\s*[-*]\s*(\d{4}-\d{2}-\d{2})\s*·\s*([^·]+?)\s*(?:·\s*(.*))?$")


def retire(folder, flags):
    """Move superseded flags to retired: `[retired …]` on the flag, or a RETIRED-FLAGS.md line
    `- <YYYY-MM-DD> · <words from the flag> · <why>`. File lines match whole words only and never
    retire a standing warning ("never", "do not", "unsafe"; only an inline marker can), and a line stops
    applying once HANDOFF.md or SUMMARY.md is rewritten more than a day after its date."""
    rules = []
    written = max(mtime(os.path.join(folder, n)) for n in ("HANDOFF.md", "SUMMARY.md"))
    for ln in read(os.path.join(folder, "RETIRED-FLAGS.md")).splitlines():
        m = RULE_LINE.match(ln)
        if not (m and len(m.group(2)) >= 4):
            continue
        try:
            until = time.mktime(time.strptime(m.group(1), "%Y-%m-%d")) + 2 * 86400
        except ValueError:
            continue
        if written > until:  # the handoff was rewritten after the rule's date, so its flags are new: keep them
            continue
        pat = re.compile(r"(?<!\w)" + re.escape(m.group(2)) + r"(?!\w)", re.I)
        rules.append((pat, f"retired {m.group(1)}: {(m.group(3) or '').strip() or 'no reason given'}"))
    out = []
    for fl, live in flags:
        tag = next((why for pat, why in rules if pat.search(fl)), None)
        if INLINE_RETIRED.search(fl):
            out.append(("⚪" + fl[1:], "retired"))
        elif tag and fl[:1] in "🔴🟠" and not STANDING.search(fl):
            out.append(("⚪" + fl[1:] + f" ({tag})", "retired"))
        else:
            out.append((fl, live))
    return out


SUPERSEDES = re.compile(r"^\s*[-*]\s*SUPERSEDES\s+(\d{4}-\d\d-\d\d(?: \d\d:\d\d)?)\s+[\"“]([^\"”]{4,})[\"”]\s*:\s*(.+)$", re.M)


def supersedes(entries):
    """(words, date, new line) for every SUPERSEDES line in the changelog, oldest first."""
    return [(m.group(2).strip(), m.group(1), m.group(3).strip()) for e in entries for m in SUPERSEDES.finditer(e[4])]


SEEN = re.compile(r"^<!-- seen ([0-9a-f]{16}) (\d+) -->$", re.M)


def flag_key(folder, fl):
    """A hash of the folder and the flag with its numbers blanked: START-HERE keeps keys only, never flag text."""
    return hashlib.sha1(f"{os.path.relpath(folder, root)}\n{re.sub(r'[0-9]+', '#', fl[1:].strip())}".encode()).hexdigest()[:16]


def rule_time(date):
    """The SUPERSEDES date as a time. A date with no clock time covers that whole day."""
    for fmt, extra in (("%Y-%m-%d %H:%M", 60), ("%Y-%m-%d", 86400)):
        try:
            return time.mktime(time.strptime(date, fmt)) + extra
        except ValueError:
            pass
    return 0


def apply_supersedes(rules, flags, nxt, folder=None):
    """A SUPERSEDES line retires a flag only when the flag was first seen before the line's date: a new flag
    raised later with the same words stays live. Flags from before first-seen dates were kept count as old."""
    out = []
    for fl, live in flags:
        hit = next((r for r in rules if r[0].lower() in fl.lower()), None)
        k = flag_key(folder, fl) if folder else None
        first = seen_before.get(k, int(time.time()) if seen_known else 0) if k else 0
        if k:
            seen_now[k] = first
        if hit and first > rule_time(hit[1]):
            hit = None
        out.append(("⚪" + fl[1:] + f" (superseded {hit[1]}: {hit[2]})", "retired") if hit and live is not False else (fl, live))
    hit = next((r for r in reversed(rules) if r[0].lower() in nxt.lower()), None) if nxt else None
    return out, (hit[2] if hit else nxt)


POINTER_PATH = re.compile(r"`(/[^`\n]+)`")


def pointer_stale(folder, key, pointer):
    """Hours a file named in the thread's local RESUME.md (else its older POINTER.md) moved on after its last handoff
    write, else 0. Dates only. The handoff write is HANDOFF.md or CHANGELOG.md in a folder RESUME.md names, or the
    shared SUMMARY.md. With none of them there is no handoff to be past, so no flag."""
    named = POINTER_PATH.findall(read(resume_file(key)) or pointer)
    marks = [os.path.join(folder, "SUMMARY.md")] + [os.path.join(d, n) for d in named if os.path.isdir(d)
                                                    for n in ("HANDOFF.md", "CHANGELOG.md")]
    written = max(mtime(p) for p in marks)
    if not written:
        return 0
    worst = 0
    for p in named:
        if not os.path.isfile(p):
            continue
        slack = 3600 if p.endswith(".jsonl") else 300
        if mtime(p) - written > slack:
            worst = max(worst, mtime(p) - written)
    return worst / 3600


def read(path):
    try:
        return open(path, encoding="utf-8").read()
    except OSError:
        return ""


def section(text, pattern):
    m = re.search(rf"^##\s*\d*\.?\s*{pattern}[^\n]*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M | re.I)
    return m.group(1).strip() if m else ""


def when(path):
    return time.strftime("%b %d %H:%M", time.localtime(os.path.getmtime(path)))


def mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def hidden_folder(folder, ids):
    """Whether a folder's thread is listed by its id only: by its own name (private-<id>, or a fence word, glued or not,
    in a readable name synced from another Mac), by POINTER.md here or in a folder above it, or by a record that
    thread_tier calls hidden. The roll-up and --unresumed use the same test."""
    name = os.path.basename(folder)
    return bool(folder_hidden(folder, root) or fenced(None, [name]) or private(None, [name]) or any(
        thread_tier(root, records, i, (), known_ids)[0] for i in ids if i in records))


def folder_kind(folder):
    """What a folder holds to resume from, best first."""
    if os.path.isfile(os.path.join(folder, "POINTER.md")):
        return f"{folder_hidden(folder, root) or 'fenced'} pointer"
    if os.path.isfile(os.path.join(folder, "HANDOFF.md")):
        return "handoff"
    if os.path.isfile(os.path.join(folder, "SUMMARY.md")):
        return "summary only"
    if glob.glob(os.path.join(glob.escape(folder), "AUTO-DIGEST*.md")):
        return "auto-backup only"
    return None


records = load_threads()
known_ids = id_folders(root)

if "--unresumed" in sys.argv:
    # Every folder a session could resume from, with what it holds (an auto-backup alone
    # counts too). A private or fenced folder is named by its id only, as in START-HERE.
    waiting = []
    for f, ids in sorted(thread_folders(root).items()):
        kind = folder_kind(f)
        if not kind or read(os.path.join(f, "RESUMED.md")).strip():
            continue
        if hidden_folder(f, ids):
            name = hidden_title(private_key(records.get(ids[0]) or {"id": ids[0]}, f))
        else:
            name = os.path.relpath(f, root)
        waiting.append((name, kind))
    print(f"{len(waiting)} folders with a handoff, backup or pointer and no RESUMED.md line:")
    for name, kind in waiting:
        print(redact(hide_words(f"- {name} · {kind}")))
    sys.exit(0)


dest = os.path.join(root, "START-HERE.md")
seen_before = {k: int(t) for k, t in SEEN.findall(read(dest))}
seen_known = "<!-- seen-keys -->" in read(dest)  # before 1.17.19 nothing was kept, so every flag then counts as old
items, seen_now = {}, {}
for folder, ids in thread_folders(root).items():
    # One folder can hold a thread and the sessions that resumed it on other accounts. The original thread's
    # record places it in the tree; the newest session's record gives the current title.
    tid = ids[0]
    newest = max((records[i] for i in ids if i in records), key=lambda r: r["last"], default={})
    f = {n: os.path.join(folder, n) for n in ("HANDOFF.md", "SUMMARY.md", "AUTO-DIGEST.md", "POINTER.md")}
    has = {n: os.path.isfile(p) for n, p in f.items()}
    digests = sorted(glob.glob(os.path.join(glob.escape(folder), "AUTO-DIGEST*.md")), key=os.path.getmtime)
    if digests:  # the newest session's backup, when the folder is shared by sessions on more than one account
        f["AUTO-DIGEST.md"], has["AUTO-DIGEST.md"] = digests[-1], True
    handoff, summary, auto = read(f["HANDOFF.md"]), read(f["SUMMARY.md"]), read(f["AUTO-DIGEST.md"])
    rec = records.get(tid, {})
    title = newest.get("title") or rec.get("title") or os.path.basename(folder)
    # Hidden by its own name (private-<id>, or a fence word, glued or not, in a readable name synced from another Mac),
    # by POINTER.md here or in a folder above it, or by a record that thread_tier calls hidden.
    hide = hidden_folder(folder, ids)
    key = private_key(rec or {"id": tid}, folder) if hide else None
    if hide:
        title = hidden_title(key)  # the id only, never the title
    resumed = read(os.path.join(folder, "RESUMED.md")).strip().splitlines()
    entries = changelog(folder)
    resumed_at = os.path.getmtime(os.path.join(folder, "RESUMED.md")) if resumed else 0
    if entries and entries[-1][0] >= resumed_at - 60:
        when_, acct, _, _, _ = entries[-1]
        status = f"updated {time.strftime('%b %d %H:%M', time.localtime(when_))} on {acct} · {len(entries)} changelog entries"
    elif resumed:
        status = "resumed: " + resumed[-1].lstrip("- ")
    elif has["POINTER.md"] and read(f["POINTER.md"]).count("Private thread"):
        status = "private: full handoff outside the shared folder (see POINTER.md), on this Mac"
    elif has["POINTER.md"]:
        status = "fenced: nothing copied, resume from the local transcript"
    elif has["HANDOFF.md"]:
        status = f"handoff written {when(f['HANDOFF.md'])}"
        if has["AUTO-DIGEST.md"] and os.path.getmtime(f["AUTO-DIGEST.md"]) > os.path.getmtime(f["HANDOFF.md"]) + 3600:
            status += f" · auto-backup newer ({when(f['AUTO-DIGEST.md'])}): work moved on since the handoff"
    elif has["AUTO-DIGEST.md"]:
        status = f"auto-backup only, {when(f['AUTO-DIGEST.md'])}: no handoff written yet"
    else:
        status = "⚪ pending: no handoff or backup yet"
    m = re.search(r"^\s*[-*]?\s*\**Next[^:\n]*:\**\s*(.+)$", summary or section(handoff, r"Where we stopped"), re.M | re.I)
    nxt = m.group(1).strip() if m else ""
    flags = parse_flags(summary + "\n" + section(handoff, r"Transfer check"))
    if entries and entries[-1][0] > max(mtime(f["SUMMARY.md"]), mtime(f["HANDOFF.md"])):
        # The newest changelog entry is newer than the summary: its red-flag line is the current one.
        newest = [l for l in entries[-1][4].splitlines() if FLAGS_LINE.match(l.strip())]
        if newest:
            flags = parse_flags("\n".join(newest))
    if not flags and auto and not handoff:
        mine = auto.split("## Elsewhere on this Mac")[0].split("\n---\n")[0]
        flags = parse_flags(mine)
    flags = retire(folder, [recheck(fl) for fl in flags])
    flags, nxt = apply_supersedes(supersedes(entries), flags, nxt, folder)
    decisions = section(handoff, r"Open decisions")
    if hide:
        # A hidden thread's flag, next and decision lines come from its own files and can
        # name private details no fence word covers. START-HERE keeps the level and where to read it, nothing else.
        flags = [(f"{fl[:1]} a flag in its private handoff: read it on this Mac (handoff_tree.py {key})", live)
                 for fl, live in flags]
        nxt, decisions = "", ""
    if has["POINTER.md"]:
        late = pointer_stale(folder, key, read(f["POINTER.md"]))
        if late:
            flags.append((f"🔴 worked past its handoff, {max(late, 0.1):.1f} hours: a file its POINTER.md names is newer than "
                          f"its last handoff write (dates only). Update its full handoff", True))
    written = max(mtime(f["HANDOFF.md"]), mtime(f["SUMMARY.md"]), mtime(os.path.join(folder, "CHANGELOG.md")))
    if (has["HANDOFF.md"] or has["SUMMARY.md"]) and not has["POINTER.md"]:
        trs = [t for t in (find_transcript(i) for i in ids) if t]
        newest_tr = max((mtime(t) for t in trs), default=0)
        if newest_tr - written > 3600:
            flags.append((f"🔴 worked past its handoff, {(newest_tr - written) / 3600:.0f} hours: its transcript moved on "
                          f"after the last handoff write; update the handoff or read the transcript tail", True))
        log = mtime(os.path.join(folder, "CHANGELOG.md"))
        # Update mode before 1.13 never refreshed RESUME-PROMPT.md, so an older one is a check, not a red flag.
        for name, mark in (("SUMMARY.md", "🔴"), ("RESUME-PROMPT.md", "🟠")):
            p = os.path.join(folder, name)
            if log and os.path.isfile(p) and log - mtime(p) > 300:
                flags.append((f"{mark} CHANGELOG.md is newer than {name}: refresh {name} before resuming", True))
    host = other_host(folder)
    if host:
        status += f" · 🟠 last written on another Mac ({host[0]}, {host[2]})"
    if hide and not HIDDEN_NAME.match(os.path.basename(folder)):
        folder_shown = f"(readable name; run handoff_tree.py {key} --create to rename it to private-{key})"
    else:
        folder_shown = folder
    items[tid] = dict(folder=folder, shown=folder_shown, title=title, status=status, next=nxt, flags=flags,
                      decisions=decisions, parent=rec.get("parent"))

# Parent: the session record first, then the nearest enclosing thread folder.
by_folder = {v["folder"]: k for k, v in items.items()}
id_of = {i: tid for f, ids in thread_folders(root).items() for i in ids for tid in [ids[0]]}
for it in items.values():
    it["parent"] = id_of.get(it["parent"], it["parent"])
for tid, it in items.items():
    if it["parent"] not in items:
        up, it["parent"] = os.path.dirname(it["folder"]), None
        while up.startswith(root) and up != root:
            if up in by_folder:
                it["parent"] = by_folder[up]
                break
            up = os.path.dirname(up)
children = {}
for tid, it in sorted(items.items(), key=lambda kv: kv[1]["title"].lower()):
    children.setdefault(it["parent"], []).append(tid)

red = [(it["title"], fl) for it in items.values() for fl, live in it["flags"] if live is True and not fl.startswith("🟠")]
check = [(it["title"], fl) for it in items.values() for fl, live in it["flags"] if live is True and fl.startswith("🟠")]
gone = [(it["title"], fl) for it in items.values() for fl, live in it["flags"] if live is False]
retired = [(it["title"], fl) for it in items.values() for fl, live in it["flags"] if live == "retired"]
out = ["# Start here: handoff roll-up", "",
       f"{len(items)} threads. Resume the top threads first; each one starts its own children.",
       "Rebuild this page any time: `python3 -I handoff_rollup.py`.", "", "## Red flags", ""]
out += [f"- **{t}**: {fl.lstrip('- ').strip()}" for t, fl in red] or ["🟢 None found."]
if check:
    out += ["", "To check:", ""] + [f"- **{t}**: {fl}" for t, fl in check]
if gone:
    out += ["", "Checked and gone (no action):", ""] + [f"- **{t}**: {fl}" for t, fl in gone]
if retired:
    out += ["", "Retired (no action; a later session found these superseded):", ""] + [f"- **{t}**: {fl}" for t, fl in retired]
out += ["", "## Threads", ""]


def walk(key, depth):
    for tid in children.get(key, []):
        it = items[tid]
        pad = "  " * depth
        out.append(f"{pad}- **{it['title']}** · {it['status']}")
        if it["next"]:
            out.append(f"{pad}  next: {it['next']}")
        out.append(f"{pad}  folder: `{it['shown']}`")
        walk(tid, depth + 1)


walk(None, 0)

legacy, index = [], os.path.join(root, "INDEX.md")
if os.path.isfile(index):
    seen = set()
    for line in reversed(open(index, encoding="utf-8").read().splitlines()):
        cells = [c.strip() for c in line[2:].split("|")] if line.startswith("- ") else []
        path = next((c for c in cells if c.endswith(".md") and "/" in c), None)
        tid = next((c.split()[1] for c in cells if c.startswith("transcript ")), None)
        if not path or path in seen or (tid and tid in items) or not os.path.isfile(path) or os.path.dirname(path) in by_folder:
            continue
        seen.add(path)
        legacy.append(f"- **{cells[2]}** ({cells[1]}) · {cells[0]}\n  file: `{path}`")
if legacy:
    out += ["", "## Older single-file handoffs", ""] + legacy[::-1]

out += ["", "## Open decisions for the user (from every handoff)", ""]
for it in items.values():
    if it["decisions"]:
        out.append(f"### {it['title']}\n\n{it['decisions']}\n")

def norm(line):
    return re.sub(r"\d+(\.\d+)?", "#", line)


old_red = set(norm(l) for l in read(dest).split("## Red flags")[-1].split("\n## ")[0].splitlines() if l.startswith("- **"))
new_red = [l for l in out[out.index("## Red flags") + 2:] if l.startswith("- **") and not l.startswith("- **New")]
new_red = new_red[:len(red)]
fresh = [l for l in new_red if norm(l) not in old_red] if os.path.isfile(dest) else []
if fresh:
    at = out.index("## Red flags") + 2
    out[at:at] = ["New since the last roll-up:", ""] + fresh + ["", "All:", ""]
out += ["", "<!-- seen-keys -->"] + [f"<!-- seen {k} {t} -->" for k, t in sorted(seen_now.items())]  # first-seen times, keys only
open(dest, "w", encoding="utf-8").write(redact(hide_words("\n".join(out) + "\n")))
fresh = [hide_words(l) for l in fresh]
print(f"Wrote {dest}: {len(items)} threads, {len(red)} red flags" + (f", {len(legacy)} older files" if legacy else "")
      + (f", {len(fresh)} new since the last roll-up:\n" + "\n".join(fresh) if fresh else ""))
