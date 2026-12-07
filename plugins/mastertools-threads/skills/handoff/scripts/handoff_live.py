#!/usr/bin/env python3
"""Find live work an account switch could lose: renders and encodes, dev servers, busy terminals,
unsaved documents, and uncommitted git work.

Usage: handoff_live.py [--thread ID] [--paths DIR ...] [--all] [--no-apps] [--no-git DIR ...] [--scratch DIR]
       handoff_live.py --deployed SOURCE COPY [SOURCE COPY ...]
  --thread   this thread's transcript id. A process started from that Claude session is this thread's.
  --paths    folders this thread works in. Matching processes and repos are marked as this thread's.
  --all      count other threads' items as red too (for the top thread or a whole-Mac check).
  --no-apps  skip asking open apps about unsaved documents (AppleScript). The auto-backup uses this.
  --no-git   repos under these folders are read as files (branch from .git/HEAD), never with git: for projects whose
             rules forbid running git there. Their state shows as ⚪ unverified.
  --scratch  the session's scratchpad folder: every file in it is listed 🟠 (scripts first), since it goes with the
             session. Copy what the work needs into the project and name it in the handoff.
With --thread it also lists the memory files of the thread's project folder (user-wide ones marked) and says when the
thread runs in an app workspace that other sessions share. With --paths it lists the allow-list entries in their
.claude/settings files (risky ones 🟠), and armed job markers (.ready with no .done, .cmd, .release, .held) as 🟠:
a resumed thread must never restart those jobs.
  --deployed compare each source file or folder with its deployed copy, byte for byte, and exit. Use it for the
             handoff's state-on-disk section instead of saying from memory that something is installed or live.

The key check: a process whose parent chain runs through a Claude process was started from a Claude
session (for example a background render). It can die when that session, the app, or the account goes away.
Ownership needs evidence: the launching transcript (--resume/--session-id in the process chain) or the process
working folder inside --paths, or a --paths folder named in its command line. Without any, a process or app is
"owner unknown": 🟠 under the headline, to check by hand, not 🔴.
Online-only files (Dropbox placeholders) in --paths show as 🟠 with a count: searches there can come back empty.
Lines starting with 🔴 need action before switching. ⚪ lines are fine or only informational.
"""
import os, re, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handoff_common import HOME, app_workspace, find_transcript, load_threads, redact  # noqa: E402

args = sys.argv[1:]
if "--help" in args or "-h" in args:
    print(__doc__.strip())
    sys.exit(0)


SKIP_DIRS = (".git", "__pycache__", "node_modules")


def _walk(base, problems):
    """rel path -> full path for every file under base, following folder links but not loops."""
    found = {}
    def err(e):
        problems.append(f"unreadable: {os.path.relpath(e.filename, base)} ({e.strerror})")
    for dirpath, dirs, files in os.walk(base, followlinks=True, onerror=err):
        rel = os.path.relpath(dirpath, base)
        parts = [] if rel == "." else rel.split(os.sep)
        chain = [os.path.realpath(os.path.join(base, *parts[:i])) for i in range(len(parts))]
        if os.path.realpath(dirpath) in chain:  # a link back to a parent: a loop, so stop here
            dirs[:] = []
            continue
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            if f == ".DS_Store" or f.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, f)
            found[os.path.relpath(full, base)] = full
    return found


def _same(a, b):
    import filecmp
    try:
        return filecmp.cmp(a, b, shallow=False), None
    except OSError as e:
        return False, e.strerror or type(e).__name__


def deployed(pairs):
    """⚪ same / 🟠 differs / 🟠 missing for each (source, copy) pair. Folders compare every file, both ways,
    skipping .git, __pycache__, node_modules, .DS_Store and .pyc."""
    out = []
    for src, dst in pairs:
        s, d = os.path.expanduser(src), os.path.expanduser(dst)
        if not os.path.exists(s) or not os.path.exists(d):
            out.append(f"🟠 deployed check: {s if not os.path.exists(s) else d} does not exist")
            continue
        if os.path.isfile(s) or os.path.isfile(d):
            if not (os.path.isfile(s) and os.path.isfile(d)):
                out.append(f"🟠 differs (one is a file, one a folder): {s} vs {d}")
                continue
            same, err = _same(s, d)
            out.append(f"🟠 unreadable ({err}): {s} vs {d}" if err else f"{'⚪ same' if same else '🟠 differs'}: {s} vs {d}")
            continue
        diff = []
        src_files, dst_files = _walk(s, diff), _walk(d, diff)
        for rel in sorted(set(src_files) | set(dst_files)):
            if rel not in dst_files:
                diff.append(f"only in source: {rel}")
            elif rel not in src_files:
                diff.append(f"only in copy: {rel}")
            else:
                same, err = _same(src_files[rel], dst_files[rel])
                if err:
                    diff.append(f"unreadable: {rel} ({err})")
                elif not same:
                    diff.append(f"changed: {rel}")
        note = " (skipped: .git, __pycache__, node_modules, .DS_Store, .pyc)"
        if diff:
            out.append(f"🟠 differs ({len(diff)} files): {s} vs {d}{note}\n" + "\n".join("   " + x for x in sorted(diff)[:20])
                       + (f"\n   … {len(diff) - 20} more" if len(diff) > 20 else ""))
        else:
            out.append(f"⚪ same: {s} vs {d}{note}")
    return out


if "--deployed" in args:
    rest = args[args.index("--deployed") + 1:]
    rest = rest[:next((i for i, a in enumerate(rest) if a.startswith("--")), len(rest))]
    if not rest or len(rest) % 2:
        sys.exit("--deployed needs pairs: SOURCE COPY [SOURCE COPY ...]")
    print(redact("\n".join(deployed(list(zip(rest[0::2], rest[1::2]))))))
    sys.exit(0)
no_apps = "--no-apps" in args
explicit_all = "--all" in args
paths = []
named = set()  # --paths as given, before symlinks resolve, to match command lines
thread = args[args.index("--thread") + 1] if "--thread" in args and args.index("--thread") + 1 < len(args) else None
if "--paths" in args:
    i = args.index("--paths") + 1
    while i < len(args) and not args[i].startswith("--"):
        paths.append(os.path.realpath(os.path.expanduser(args[i])))
        named.add(os.path.expanduser(args[i]).rstrip(os.sep))
        i += 1


def values(name):
    if name not in args:
        return []
    i, out = args.index(name) + 1, []
    while i < len(args) and not args[i].startswith("--"):
        out.append(os.path.realpath(os.path.expanduser(args[i])))
        i += 1
    return out


no_git = values("--no-git")
scratch = (values("--scratch") or [None])[0]
for p in no_git:
    if p not in paths:
        paths.append(p)

RENDER = re.compile(r"c4dpy|Cinema 4D|/Commandline|redshiftCmdLine|aerender|After Effects|Media Encoder|ffmpeg|"
                    r"/blender|Premiere Pro|hython|/Nuke|DaVinci Resolve|Compressor|HandBrake", re.I)
SERVER = re.compile(r"\b(vite|next dev|next-server|webpack|astro|wrangler|http\.server|uvicorn|gunicorn|flask|"
                    r"rails server|npm run (dev|start|serve)|pnpm (dev|start)|yarn (dev|start)|bun (dev|run))\b", re.I)
MCP = re.compile(r"mcp[_-]?server|/mcp/|modelcontextprotocol|\bmcp\b", re.I)  # a tool server, not a job
INTERPRETERS = re.compile(r"^(node|python\d*(\.\d+)?|npx|uvx|uv|bun|deno|ruby|bash|sh|zsh)$", re.I)


def tool_server(args):
    """True when the program, or the script an interpreter runs, is a tool server. Only those words count, so a job
    whose file arguments say mcp is still a job."""
    words = args.split()
    if not words:
        return False
    picked = [words[0]]
    if INTERPRETERS.match(os.path.basename(words[0])):
        picked += [w for w in words[1:] if not w.startswith("-")][:1]
    return any(MCP.search(w) for w in picked)
CLAUDE = re.compile(r"/claude(\s|$)|claude-code/|Claude\.app/|Claude Helper", re.I)
TERM_APP = re.compile(r"Terminal\.app|iTerm|Warp\.app|Ghostty|kitty|Alacritty|WezTerm", re.I)
SHELL = re.compile(r"^-?(zsh|bash|fish|sh|login)(\s|$)|/(zsh|bash|fish|sh|login)(\s|$)")
DOC_APPS = ("TextEdit", "Pages", "Keynote", "Numbers", "Photoshop", "Illustrator", "InDesign")
OPAQUE_APPS = ("After Effects", "Cinema 4D", "Premiere Pro", "Blender", "DaVinci Resolve", "Final Cut Pro", "Audition")


def run(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


procs = {}
for ln in run(["ps", "-axo", "pid=,ppid=,etime=,args="]).splitlines():
    m = re.match(r"\s*(\d+)\s+(\d+)\s+(\S+)\s+(.*)", ln)
    if m:
        procs[int(m.group(1))] = dict(ppid=int(m.group(2)), etime=m.group(3), args=m.group(4))
me = os.getpid()


def chain(pid):
    seen, out = set(), []
    while pid in procs and pid not in seen and pid > 1:
        seen.add(pid)
        pid = procs[pid]["ppid"]
        if pid in procs:
            out.append(pid)
    return out


def under_claude(pid):
    return any(CLAUDE.search(procs[a]["args"]) for a in chain(pid))


OWNER = re.compile(r"--(?:resume|session-id)[ =]([0-9a-f-]{36})")


def owner(pid):
    """The transcript id of the Claude session a process was started from, if any. Stops at the nearest Claude
    process: one with no id means owner unknown, never the id of a session further up (nested runs)."""
    for a in [pid, *chain(pid)]:
        m = OWNER.search(procs[a]["args"]) if a in procs else None
        if m:
            return m.group(1)
        if a in procs and CLAUDE.search(procs[a]["args"]):
            return None
    return None


def cwd(pid):
    out = run(["lsof", "-a", "-d", "cwd", "-p", str(pid), "-Fn"], 5)
    return next((l[1:] for l in out.splitlines() if l.startswith("n")), "")


def inside(where):
    where = os.path.realpath(where) if where else ""
    return bool(where) and any(where == p or where.startswith(p.rstrip(os.sep) + os.sep) for p in paths)


def mine(where, pid=None, text=""):
    """True or False with evidence (launching transcript, then working folder, then a --paths folder named in the
    command line), else None: owner unknown."""
    who = owner(pid) if pid is not None else None
    if who and thread:
        return who == thread
    if inside(where) or any(p and p in text for p in set(paths) | named):
        return True
    return False if who else None


def short(a, n=110):
    return a if len(a) <= n else a[:n] + "…"


red, info, elsewhere, warn = [], [], [], []
own = set(chain(me)) | {me}
scope_all = "--all" in args or not (paths or thread)


def report(line, is_mine, is_red):
    """Red counts only this thread's items, unless --all or no --paths were given. is_mine None means no evidence
    of an owner: 🟠 "owner unknown", listed under the headline to check by hand, unless --all asked for every item as red."""
    if is_red and (is_mine or (scope_all and (is_mine is not None or explicit_all or not (paths or thread)))):
        red.append("🔴 " + line)
    elif is_red and is_mine is None:
        warn.append("🟠 Check by hand, owner unknown (no launching transcript, working folder or path ties it to this thread). " + line)
    elif is_red:
        elsewhere.append("🟠 " + line)
    else:
        info.append("⚪ " + line)


# 1. Renders, encodes and dev servers. Report only the top of each matching process chain.
hits = {}
for pid, p in sorted(procs.items()):
    if pid in own or "handoff_live" in p["args"] or p["args"].startswith(("ps ", "lsof ")):
        continue
    kind = "render/encode" if RENDER.search(p["args"]) else "dev server" if SERVER.search(p["args"]) else None
    if kind and tool_server(p["args"]):
        continue
    if kind and not re.search(r"\.app/Contents/(Frameworks|Helpers|PlugIns|XPCServices)/|crashpad", p["args"]):
        hits[pid] = kind
reported = set()
for pid, kind in hits.items():
    if any(a in hits for a in chain(pid)):
        continue  # its parent already matched; one line per job
    p = procs[pid]
    kids = [k for k in hits if pid in chain(k)]
    reported.update([pid, *kids])
    where = cwd(pid) or next((cwd(k) for k in kids), "")
    is_mine = mine(where, pid, p["args"])
    parent = procs.get(p["ppid"], {}).get("args", "")
    desc = (f"{kind}, pid {pid}, parent pid {p['ppid']} ({short(parent, 50)}), running {p['etime']}: {short(p['args'])}"
            + (f" (in {where})" if where else ""))
    if under_claude(pid):
        report(f"Started from a Claude session, so it can die at the switch. Let it finish, or relaunch it on its own. {desc}", is_mine, True)
    elif is_mine:
        report(f"Runs on its own and survives the switch. {desc}", True, False)

# 2. Listening ports from Claude-started processes not already reported, one line per process
ports, pid = {}, None
for ln in run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpn"], 8).splitlines():
    if ln.startswith("p"):
        pid = int(ln[1:])
    elif ln.startswith("n") and pid in procs and pid not in own:
        ports.setdefault(pid, []).append(ln[1:].split(":")[-1])
for pid, plist in ports.items():
    if pid in reported or any(a in reported for a in chain(pid)) or CLAUDE.search(procs[pid]["args"]) or not under_claude(pid):
        continue
    where = cwd(pid)
    report(f"Server on port {', '.join(sorted(set(plist)))} was started from a Claude session (pid {pid}): {short(procs[pid]['args'], 80)}"
           + (f" (in {where})" if where else ""), mine(where, pid, procs[pid]["args"]), True)

# 3. Busy terminals in terminal apps (Terminal, iTerm and others). Claude's own terminal panel is checked by the skill
# with its terminal tools, because its shells can't be told apart from Claude's tool calls here.
for pid, p in procs.items():
    parent = procs.get(p["ppid"])
    if pid in own or pid in reported or not parent or not SHELL.search(parent["args"]) or SHELL.search(p["args"]):
        continue
    anc = chain(pid)
    if any(CLAUDE.search(procs[a]["args"]) for a in anc) or not any(TERM_APP.search(procs[a]["args"]) for a in anc):
        continue
    where = cwd(pid)
    report(f"Busy terminal, pid {pid}, running {p['etime']}: {short(p['args'])}" + (f" (in {where})" if where else "")
           + ". Closing that terminal window stops it.", mine(where, None, p["args"]), False)

# 4. Open documents with unsaved changes
apps = {}
for p in procs.values():
    m = re.search(r"/([^/]+)\.app/Contents/MacOS/", p["args"])
    if m and ".app/Contents/MacOS/" in p["args"] and "/Contents/Frameworks/" not in p["args"]:
        apps.setdefault(m.group(1), True)
if no_apps:
    info.append("⚪ Unsaved documents not checked (auto-backup skips the app questions).")
else:
    for name in sorted(apps):
        if any(k in name for k in DOC_APPS):
            script = f'tell application "{name}" to get name of every document whose modified is true'
            try:
                r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, errors="replace", timeout=8)
            except subprocess.TimeoutExpired:
                info.append(f"⚪ {name} is open; it didn't answer in 8 seconds (a macOS permission prompt may be waiting). Check it by hand.")
                continue
            if r.returncode != 0:
                info.append(f"⚪ {name} is open; couldn't ask it about unsaved documents ({short(r.stderr.strip(), 70)}). Check by hand.")
            elif r.stdout.strip():
                report(f"Unsaved in {name}: {r.stdout.strip()}", None, True)
        elif any(k in name for k in OPAQUE_APPS):
            report(f"{name} is open. It can't report unsaved changes, so save in it by hand.", None, True)

# 5. Online-only files (Dropbox placeholders) in this thread's folders: reads and searches there can come back empty.
SF_DATALESS = 0x40000000


def placeholder(fp, st):
    if getattr(st, "st_flags", 0) & SF_DATALESS or (st.st_size > 0 and getattr(st, "st_blocks", 1) == 0):
        return True
    if st.st_size == 0 and "Dropbox" in fp:
        return True
    try:
        return "com.dropbox.placeholder" in os.listxattr(fp)
    except (AttributeError, OSError):
        return _xattr_has(fp)


def _xattr_has(fp):
    """macOS has no os.listxattr; ask libc instead."""
    try:
        import ctypes
        libc = ctypes.CDLL(None, use_errno=True)
        return libc.getxattr(fp.encode(), b"com.dropbox.placeholder", None, 0, 0, 0x0001) >= 0
    except (OSError, AttributeError):
        return False


ARMED = re.compile(r"\.(cmd|release\w*|held\w*)$|\.(release|held)\.", re.I)
# macOS asks the app that started this script for the media library, photos, contacts or calendars the moment a walk
# reads one of these folders (for example, from threads that
# work in the home folder). None of them holds thread work, so the walk steps around them, unless the folder named
# is itself inside one.
_H = os.path.realpath(os.path.expanduser("~"))
PRIVACY_DIRS = tuple(os.path.join(_H, *x.split("/")) for x in (
    "Music", "Pictures", "Movies", "Library/Calendars", "Library/Reminders", "Library/Application Support/AddressBook"))


def _guarded(path):
    return any(path == g or path.startswith(g + os.sep) for g in PRIVACY_DIRS)


armed = []
for p in paths:
    count, seen, base = 0, 0, p.rstrip(os.sep).count(os.sep)
    inside_guarded = _guarded(os.path.realpath(p))
    for d, dirs, files in os.walk(p):
        if not inside_guarded:
            dirs[:] = [x for x in dirs if not _guarded(os.path.join(d, x))]  # paths are resolved and the walk skips links
        names = set(files)
        for f in files:
            stem = f[:-len(".ready")] if f.endswith(".ready") else None
            if (stem is not None and stem + ".done" not in names) or ARMED.search(f):
                armed.append(os.path.join(d, f))
        dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("node_modules", "__pycache__")]
        if d.count(os.sep) - base >= 4:
            dirs[:] = []
        for f in files:
            seen += 1
            fp = os.path.join(d, f)
            try:
                st = os.lstat(fp)
            except OSError:
                continue
            if not f.startswith(".") and placeholder(fp, st):
                count += 1
        if seen > 20000:
            break
    if count:
        warn.append(f"🟠 {count} online-only files in {p} (Dropbox placeholders). Searches and reads there can come back "
                    f"empty; make the folder available offline before trusting a \"not found\".")

for f in sorted(set(armed))[:20]:
    warn.append(f"🟠 Armed job marker: {f}. A runner may still act on it; a resumed thread must never restart or re-arm "
                f"that job. Name it in the handoff.")


def git_dir(p):
    while p and p != os.path.dirname(p):
        if os.path.exists(os.path.join(p, ".git")):
            return p
        p = os.path.dirname(p)
    return None


def head_of(top):
    g = os.path.join(top, ".git")
    try:
        if os.path.isfile(g):  # a worktree: "gitdir: <path>"
            g = open(g, encoding="utf-8").read().split(":", 1)[1].strip()
        head = open(os.path.join(g, "HEAD"), encoding="utf-8").read().strip()
    except (OSError, IndexError):
        return "unreadable"
    return head[len("ref: refs/heads/"):] if head.startswith("ref: refs/heads/") else "detached " + head[:8]


# 6. Git work in this thread's repos. Folders under --no-git are read as files only.
repos, file_only = [], []
for p in paths:
    if any(p == n or p.startswith(n + os.sep) for n in no_git):
        top = git_dir(p)
        if top and top not in file_only:
            file_only.append(top)
            info.append(f"⚪ {top}: git state unverified (project rule: no git here). Branch from .git/HEAD: {head_of(top)}. "
                        f"Uncommitted and unpushed work not checked; say so in the handoff.")
        continue
    top = run(["git", "-C", p, "rev-parse", "--show-toplevel"], 5).strip()
    if top and top not in repos:
        repos.append(top)
for top in repos:
    dirty = len(run(["git", "-C", top, "status", "--porcelain"]).splitlines())
    branch = run(["git", "-C", top, "branch", "--show-current"]).strip() or "detached"
    # Only this worktree's own branch counts against the thread. `--branches` would also see every other worktree's
    # branches of a shared repo and blame them on this thread.
    # On no remote at all, never "ahead of @{u}": a deleted upstream makes @{u}..HEAD print nothing (a false green),
    # and an upstream on another branch counts commits already pushed elsewhere (a false red).
    unpushed = run(["git", "-C", top, "log", "--oneline", "HEAD", "--not", "--remotes"]).splitlines()
    others = []
    for b in run(["git", "-C", top, "for-each-ref", "--format=%(refname:short)", "refs/heads"]).splitlines()[:40]:
        if b and b != branch:
            n = run(["git", "-C", top, "rev-list", "--count", b, "--not", "--remotes", "HEAD"]).strip()
            if n.isdigit() and int(n):
                others.append(f"{b} ({n})")
    if others:
        info.append(f"⚪ {top}: other branches with commits on no remote, not this thread's branch "
                    f"(other worktrees or old branches): " + ", ".join(others[:8]) + (f", … {len(others) - 8} more" if len(others) > 8 else ""))
    if dirty:
        red.append(f"🔴 {dirty} uncommitted files in {top} (branch {branch}). Commit or note them.")
    if unpushed:
        red.append(f"🔴 {len(unpushed)} commits on branch {branch} in {top} aren't on any remote. Push or note them.")
    if dirty:
        files = [ln[3:] for ln in run(["git", "-C", top, "status", "--porcelain"]).splitlines()]
        red[-1 - bool(unpushed)] += " Files: " + ", ".join(files[:10]) + (f", … {len(files) - 10} more" if len(files) > 10 else "")
    if unpushed:
        red[-1] += " Newest: " + unpushed[0]
    last = run(["git", "-C", top, "log", "-1", "--format=%h %ci %s"]).strip()
    if last:
        info.append(f"⚪ {top} last commit: {last}")
    if not dirty and not unpushed:
        info.append(f"⚪ {top} (branch {branch}) is clean and pushed.")

# 7. Scratchpad files go with the session.
if scratch and os.path.isdir(scratch):
    found = []
    for d, dirs, files in os.walk(scratch):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        found += [os.path.join(d, f) for f in files if f != ".DS_Store"]
    found.sort(key=lambda f: (not re.search(r"\.(py|sh|zsh|js|mjs|ts|jsx|rb|pl|swift)$", f), f))
    for f in found[:30]:
        warn.append(f"🟠 Scratchpad file, deleted with the session: {f}. Copy it into the project if the work needs it.")
    if len(found) > 30:
        warn.append(f"🟠 … {len(found) - 30} more scratchpad files in {scratch}")

# 8. Memory files and app workspaces. Memory lives in the transcript's project folder and is shared by every
# session there; an app workspace is deleted with its session and can be shared by many sessions.
tr = find_transcript(thread) if thread else None
if tr:
    key_dir = os.path.dirname(tr)
    recent = [f for f in os.listdir(key_dir) if f.endswith(".jsonl") and
              os.path.getmtime(os.path.join(key_dir, f)) > os.path.getmtime(tr) - 7 * 86400]
    t = load_threads().get(thread) or {}
    if t.get("cwd") and app_workspace(t["cwd"]):
        warn_line = (f"🔴 This thread runs in an app workspace ({t['cwd']}), deleted with its session, shared by "
                     f"{len(recent)} session(s) in the last 7 days. Name the project folder and carry what the work needs.")
        red.append(warn_line)
    mem = os.path.join(key_dir, "memory")
    if os.path.isdir(mem):
        for f in sorted(os.listdir(mem)):
            fp = os.path.join(mem, f)
            if not f.endswith(".md") or not os.path.isfile(fp):
                continue
            head = open(fp, encoding="utf-8", errors="replace").read(600)
            m = re.search(r"^\s*type:\s*(\w+)", head, re.M)  # also nested under metadata:
            wide = m and m.group(1).lower() in ("user", "feedback")
            info.append(f"⚪ Memory file {fp}" + (" (user-wide: keep it on the new account)" if wide else "")
                        + f"; shared by {len(recent)} session(s) here in the last 7 days.")

# 9. Allow-lists: what this thread could do without asking. Risky entries are 🟠; the home-level file shows
# only risky entries.
RISKY = re.compile(r"^(Bash|Write|Edit|MultiEdit|NotebookEdit|WebFetch|\*)(\(\s*\*?\s*\))?$|^mcp__[^_]+(?:__)?(\*)?$|"
                   r"^Bash\(.*\b(rm|git push|curl|wget|sudo|chmod|chown|ssh|scp|rsync|osascript)\b", re.I)
seen_cfg = set()
home = os.path.realpath(HOME)
for p in paths + [home]:
    d = p
    while d:
        for name in ("settings.json", "settings.local.json"):
            cfg = os.path.join(d, ".claude", name)
            if cfg in seen_cfg or not os.path.isfile(cfg):
                continue
            seen_cfg.add(cfg)
            try:
                import json
                allow = (json.load(open(cfg, encoding="utf-8")).get("permissions") or {}).get("allow") or []
            except (OSError, ValueError, AttributeError):
                continue
            risky = [a for a in allow if isinstance(a, str) and RISKY.search(a)]
            if risky:
                warn.append(f"🟠 {cfg} allows without asking: " + ", ".join(risky[:12]) + (" …" if len(risky) > 12 else "")
                            + ". The new account needs the same entries, or it will stop to ask.")
            if d != home and len(allow) > len(risky):
                info.append(f"⚪ {cfg}: {len(allow) - len(risky)} other allow-list entries.")
        if d == home or os.path.dirname(d) == d or not d.startswith(home):
            break
        d = os.path.dirname(d)

out = [f"# Live check: {len(red)} red" + ("" if scope_all else f" for this thread, {len(elsewhere)} elsewhere on this Mac") + "\n",
       "\n".join(red) if red else "🟢 Nothing found that the switch would lose" + (f" · {len(warn)} to check by hand" if warn else ".")]
if warn:
    out.append("\n" + "\n".join(warn))
if info:
    out.append("\n" + "\n".join(info))
if elsewhere:
    out.append("\n## Elsewhere on this Mac (other threads' work)\n\n" + "\n".join(elsewhere))
print(redact("\n".join(out)))
