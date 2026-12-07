#!/usr/bin/env python3
"""Per-thread checkpoints. One project's PROGRESS.md "## Now" is shared by every
thread that works in that folder, so after a compaction a thread was handed other
threads' lines. Each thread now keeps its own CHECKPOINT.md, found by its transcript id, and the start hook prints that.

Where a thread's checkpoint lives, by tier:
- plain thread: CHECKPOINT.md in its handoff folder (the folder whose .thread-id lists the id). The folder is shared by
  both accounts and every Mac, and a resumed session's id is added to the same .thread-id, so it finds the same file.
- private thread: the private place (the folder a `handoff_path:` line names, else ~/.claude/handoffs-private/<id>/),
  beside its full handoff. Never the shared folder.
- fenced thread: ~/.claude/handoffs-private/<id>/, beside its RESUME.md, on this Mac only.
- no handoff folder yet: ~/.claude/handoffs-private/<id8>/CHECKPOINT.md, read until the thread has a folder.

The checkpoint is printed only into the thread's own session (keyed by its id), like the local RESUME.md, so it keeps its
real words. It is never copied under the shared folder without passing hide_words (handoff_auto's clean()).

Fast on purpose: the start hook runs it on every start. It reads .thread-id files (id_folders) and finds the thread's own
desktop record by a byte search, never load_threads, which parses every record.

  handoff_checkpoint.py path <transcript id> [--cwd <folder>]   where this thread writes its checkpoint
  handoff_checkpoint.py show <transcript id> [--cwd <folder>]   print it (exit 1 when there is none)
  handoff_checkpoint.py busy <transcript id>                    prints "no" while it says "Safe to compact: no" (under 2 h), for a hook of your own
  handoff_checkpoint.py hook                                    the SessionStart part: reads the hook JSON on stdin
"""
import glob, json, os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handoff_common import (RECORDS, age, fenced, folder_hidden, handoff_dir, id_folders, local_folder, private,  # noqa: E402
                            private_key, private_place, resumed_ids, stray, thread_folders)

NAME = "CHECKPOINT.md"
BUSY_FOR = 2 * 3600  # a "no" older than this counts as stale
HEAD, TAIL, CAP = 1000, 1800, 3000  # the core module's start hook cuts the same way
SAFE_NO = re.compile(r"^[^A-Za-z]*safe to compact:[*_ ]*no\b", re.I | re.M)


def own_record(tid):
    """This thread's desktop session record as a small thread dict (id, local, title, cwd, parent_title), or None.
    A byte search picks the record files that hold the id, so only those are parsed. The newest wins, as in load_threads."""
    if not tid:
        return None
    needle = tid.encode()
    best = None
    for f in glob.glob(os.path.join(RECORDS, "*", "*", "local_*.json")):
        try:
            with open(f, "rb") as fh:
                raw = fh.read()
            if needle not in raw:
                continue
            d = json.loads(raw)
        except (OSError, ValueError):
            continue
        if d.get("cliSessionId") != tid:
            continue
        t = dict(id=tid, local=d.get("sessionId", ""), title=(d.get("title") or "").strip(),
                 cwd=d.get("cwd") or d.get("originCwd") or "", parent_title=(d.get("spawnedFrom") or {}).get("title"),
                 last=d.get("lastActivityAt") or 0)
        if best is None or t["last"] >= best["last"]:
            best = t
    return best


def linked_folder(root, local):
    """The older folder whose RESUMED.md names this session's local_ id (as resume_links, for one session)."""
    if not local:
        return None
    for folder in sorted(thread_folders(root), key=lambda f: (f.count(os.sep), f)):
        try:
            text = open(os.path.join(folder, "RESUMED.md"), encoding="utf-8").read()
        except OSError:
            continue
        if any(len(s) >= 12 and local.startswith(s) for s in resumed_ids(text)):
            return folder
    return None


def locate(tid, cwd="", root=None, known=None, thread=None):
    """dict(path, tier, folder, local_only): where this thread's checkpoint is written. thread may be passed (handoff_auto
    has it); else the thread's own record is read. Hidden by its title, working folder or parent's title, or by its
    shared folder (private-<id> or POINTER.md, here or above it); a hidden thread never gets a path under the shared root."""
    root = root or handoff_dir()
    known = known if known is not None else id_folders(root)
    t = thread if thread is not None else own_record(tid)
    folder = known.get(tid)
    if (not folder or stray(folder, tid)) and t:
        folder = linked_folder(root, t.get("local")) or folder
    base = dict(t or {}, id=tid)
    base.setdefault("title", "")
    base.setdefault("cwd", "")
    extra = [cwd] if cwd else []
    tier = "fenced" if fenced(base, extra) else "private" if private(base, extra) else None
    pt = {"title": (t or {}).get("parent_title") or ""}
    if not tier and pt["title"]:
        tier = "fenced" if fenced(pt) else "private" if private(pt) else None
    if not tier and folder:
        tier = folder_hidden(folder, root)
    if tier == "fenced":
        where = local_folder(private_key(base, folder))
    elif tier == "private":
        where = private_place(base, False, tuple(extra), folder, [], None)["folder"]
    elif folder:
        where = folder
    else:
        where = local_folder(tid[:8])
    return dict(path=os.path.join(where, NAME), tier=tier, folder=folder, local_only=not under(where, root))


def under(path, root):
    r = os.path.realpath(root).rstrip(os.sep) + os.sep
    return os.path.realpath(path).startswith(r)


def candidates(loc, tid):
    """The checkpoint path, then the no-folder fallback a thread used before its folder existed (on this Mac only)."""
    out = [loc["path"]]
    early = os.path.join(local_folder(tid[:8]), NAME)
    if early not in out:
        out.append(early)
    return out


def current(loc, tid):
    """(path, text) of the newest checkpoint this thread has, or (None, None)."""
    hits = [p for p in candidates(loc, tid) if os.path.isfile(p)]
    if not hits:
        return None, None
    p = max(hits, key=os.path.getmtime)
    try:
        return p, open(p, encoding="utf-8").read()
    except OSError:
        return None, None


def now_section(text):
    """The "## Now" section when the file has one, else the whole file, without trailing blank lines."""
    m = re.search(r"^## Now\b.*?(?=^## |\Z)", text, re.M | re.S)
    return (m.group(0) if m else text).rstrip()


def capped(text, path):
    """Keep a long checkpoint's first lines (step, next action) and its newest lines, as print_now does."""
    if len(text) <= CAP:
        return text
    lines = [l[:1000] for l in text.splitlines()]
    h = t = 0
    for i, l in enumerate(lines):
        t += len(l) + 1
        if t > HEAD:
            break
        h = i + 1
    s, t = len(lines), 0
    for i in range(len(lines) - 1, h - 1, -1):
        t += len(lines[i]) + 1
        if t > TAIL:
            break
        s = i
    if h == 0 and s >= len(lines):
        s = len(lines) - 1
    keep = lines[:h] + (["..."] if s > h else []) + lines[s:]
    return (f"(This checkpoint is long, so only its first and newest lines are below. Read the whole file {path} before "
            "acting.)\n" + "\n".join(keep))


def busy(loc, tid):
    p, text = current(loc, tid)
    return bool(p) and time.time() - os.path.getmtime(p) < BUSY_FOR and bool(SAFE_NO.search(now_section(text)))


def path_line(loc):
    where = " (on this Mac only)" if loc["local_only"] else ""
    return (f"This thread's own checkpoint: {loc['path']}{where}. Keep this thread's current step and next "
            f"action there, as a \"## Now\" section. The \"Safe to compact\" line stays in the project's PROGRESS.md, which is "
            f"shared by every thread in its folder and is the file the compaction guard reads.")


def hook():
    """SessionStart: on a compaction or a resume, print this thread's own checkpoint; on every start, the path line.
    Exit 0 when a checkpoint was printed, else 1."""
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 1
    tid, cwd, source = data.get("session_id", ""), data.get("cwd", ""), data.get("source", "")
    if not tid:
        return 1
    loc = locate(tid, cwd)
    shown = 1
    if source in ("compact", "resume"):
        p, text = current(loc, tid)
        if p and now_section(text):
            print(f"This thread's own checkpoint ({p}, written {age(os.path.getmtime(p))}). Resume from it:")
            print(capped(now_section(text), p))
            shown = 0
    print(path_line(loc))
    return shown


def main(argv):
    if not argv:
        print(__doc__.strip())
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "hook":
        return hook()
    cwd = ""
    if "--cwd" in rest:
        i = rest.index("--cwd")
        cwd = rest[i + 1] if i + 1 < len(rest) else ""
        rest = rest[:i] + rest[i + 2:]
    if not rest:
        print("Give a transcript id.", file=sys.stderr)
        return 2
    tid = rest[0]
    loc = locate(tid, cwd)
    if cmd == "path":
        print(loc["path"])
        return 0
    if cmd == "show":
        p, text = current(loc, tid)
        if not p:
            print(f"No checkpoint yet. Write it to {loc['path']}.")
            return 1
        print(f"{p} (written {age(os.path.getmtime(p))})\n")
        print(now_section(text))
        return 0
    if cmd == "busy":
        if busy(loc, tid):
            print("no")
        return 0
    print(f"Unknown command {cmd}.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Exception as e:  # a start hook must never break a session
        sys.stderr.write(f"handoff_checkpoint: {e}\n")
        sys.exit(1)
