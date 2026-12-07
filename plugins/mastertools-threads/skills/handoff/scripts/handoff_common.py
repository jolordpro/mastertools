"""Shared helpers for the handoff scripts: the handoff folder, the thread tree, thread folders, the fence.

The thread tree comes from the desktop app's session records
(~/Library/Application Support/Claude/claude-code-sessions/<account>/<org>/local_*.json).
Each record has `title`, `cliSessionId` (the transcript id), `isArchived`, `lastActivityAt`, `cwd`,
and for a thread started by another one, `spawnedFrom.sessionId`. Records of every account on
this machine are read, so a new account can see the old account's tree.
"""
import glob, json, os, re, socket, time

HOME = os.path.expanduser("~")
RECORDS = os.path.join(HOME, "Library", "Application Support", "Claude", "claude-code-sessions")
CONFIG = os.path.join(HOME, ".config", "handoff")
ID_FILE = ".thread-id"


def handoff_dir(arg=None):
    """The handoff folder: the argument, $HANDOFF_DIR, ~/.config/handoff/dir, this script's folder if it holds INDEX.md, ~/.claude/handoffs."""
    if arg:
        return os.path.expanduser(arg)
    if os.environ.get("HANDOFF_DIR"):
        return os.path.expanduser(os.environ["HANDOFF_DIR"])
    cfg = os.path.join(CONFIG, "dir")
    if os.path.isfile(cfg):
        line = open(cfg, encoding="utf-8").read().strip()
        if line:
            return os.path.expanduser(line)
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isfile(os.path.join(here, "INDEX.md")):
        return here
    return os.path.join(HOME, ".claude", "handoffs")


def find_transcript(tid):
    hits = glob.glob(os.path.join(HOME, ".claude", "projects", "*", tid + ".jsonl"))
    return max(hits, key=os.path.getmtime) if hits else None


def load_threads():
    """transcript id -> thread dict. Threads without a desktop record are left out (look them up by transcript)."""
    by_local, threads = {}, {}
    for f in glob.glob(os.path.join(RECORDS, "*", "*", "local_*.json")):
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        tid = d.get("cliSessionId")
        if not tid:
            continue
        sp = d.get("spawnedFrom") or {}
        t = dict(id=tid, local=d.get("sessionId", ""), title=(d.get("title") or "").strip() or tid[:8],
                 archived=bool(d.get("isArchived")), last=(d.get("lastActivityAt") or 0) / 1000,
                 cwd=d.get("cwd") or d.get("originCwd") or "", parent_local=sp.get("sessionId"),
                 parent_title=sp.get("title"), account=f.split(os.sep)[-3], children=[],
                 scheduled=bool(d.get("scheduledTaskId")))  # a scheduled task's run
        old = threads.get(tid)
        if old is None or t["last"] >= old["last"]:
            threads[tid] = t
        by_local[t["local"]] = tid
    for t in threads.values():
        t["parent"] = by_local.get(t["parent_local"])
    for t in sorted(threads.values(), key=lambda x: x["last"]):
        if t["parent"] in threads:
            threads[t["parent"]]["children"].append(t["id"])
    return threads


def resolve(threads, key):
    """Accept a transcript id, a local_ id, or a unique title fragment."""
    if key in threads:
        return key
    for t in threads.values():
        if t["local"] == key:
            return t["id"]
    m = re.fullmatch(r"(?:private-)?([0-9a-f]{8})", key)
    if m:  # a fenced or private thread goes by the id in its shared folder name
        ids = [t["id"] for t in threads.values() if t["id"].startswith(m.group(1))]
        if len(ids) == 1:
            return ids[0]
    # A resumed copy keeps its thread's title, so a title often matches several threads.
    # A whole-title match wins when it is the only one; anything still ambiguous returns None (title_matches lists them).
    exact = [t["id"] for t in threads.values() if t["title"].lower() == key.lower()]
    if len(exact) == 1:
        return exact[0]
    hits = title_matches(threads, key)
    return hits[0] if len(hits) == 1 else None


def title_matches(threads, key):
    """Every thread whose title holds `key` (any case), most recently active first."""
    hits = [t for t in threads.values() if key.lower() in t["title"].lower()]
    return [t["id"] for t in sorted(hits, key=lambda t: -t["last"])]


def subtree(threads, tid, depth=0):
    yield tid, depth
    for c in threads[tid]["children"]:
        yield from subtree(threads, c, depth + 1)


def safe_name(title):
    name = re.sub(r"[/:\\\x00-\x1f]+", "-", title).strip(" .-")
    return (name or "untitled")[:80]


def read_ids(folder):
    """Transcript ids in a folder's .thread-id, the original thread first. A resumed thread adds its id on a new line."""
    try:
        return [l.strip() for l in open(os.path.join(folder, ID_FILE), encoding="utf-8") if l.strip()]
    except OSError:
        return []


def add_id(folder, tid):
    if tid not in read_ids(folder):
        with open(os.path.join(folder, ID_FILE), "a", encoding="utf-8") as f:
            f.write(tid + "\n")


def thread_folders(root):
    """folder -> its transcript ids (original first), for every folder under root that holds a .thread-id file."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        if ID_FILE in filenames:
            ids = read_ids(dirpath)
            if ids:
                out[dirpath] = ids
    return out


def id_folders(root):
    """transcript id -> folder. Every id in a folder's .thread-id maps to that folder.
    When an id sits in more than one folder, a stray folder (see stray()) loses to a folder with a RESUMED.md (the only
    way folder_for adds an id to an older folder), then the folder it started (its id first in .thread-id) wins, then
    the shallowest, then by name, so every script and every listing mode picks the same one. The stray
    rule keeps this in step with folder_for once a RESUMED.md link added the id elsewhere."""
    folders = thread_folders(root)
    resumed = {tid for folder, ids in folders.items() if os.path.isfile(os.path.join(folder, "RESUMED.md"))
               for tid in ids[1:]}
    out, rank = {}, {}
    for folder, ids in folders.items():
        for i, tid in enumerate(ids):
            r = (tid in resumed and stray(folder, tid), i != 0, folder.count(os.sep), folder)
            if tid not in rank or r < rank[tid]:
                out[tid], rank[tid] = folder, r
    return out


def id_duplicates(root):
    """transcript id -> every folder whose .thread-id lists it, for ids listed in more than one."""
    seen = {}
    for folder, ids in thread_folders(root).items():
        for tid in ids:
            seen.setdefault(tid, []).append(folder)
    return {tid: sorted(f) for tid, f in seen.items() if len(f) > 1}


def stray(folder, tid):
    """A folder an auto-backup made for a thread before its RESUMED.md link existed: only this id, no HANDOFF.md."""
    return read_ids(folder) == [tid] and not os.path.isfile(os.path.join(folder, "HANDOFF.md"))


RESUMED_LINK = re.compile(r"\((local_[0-9A-Za-z-]{4,})\)")
NOT_A_RESUME = re.compile(r"\b(not resumed|fold(ed|s)?|superseded|merged?|into|child of|proposed by|started by|marked by)\b|\bparent:", re.I)
VERDICT_NOT_A_RESUME = re.compile(r"\s*·\s*(fold|not resumed|don'?t resume|merged?)\b", re.I)


def resumed_ids(text):
    """The (local_…) ids of sessions that resumed this folder. handoff-resume writes
    `- <date> · <title> (<local_ id>) · <verdict>`. Only the first id on a line counts, and only when the words before
    it don't say the thread was folded, merged or not resumed and the verdict after it doesn't start that way.
    Any other id names a different session: the one that absorbed it ("folded into X (local_…)"), its parent
    ("child of X (local_…)") or who wrote the line. Titles may hold " · " themselves, so the line is not split on it."""
    ids = []
    for line in text.splitlines():
        m = RESUMED_LINK.search(line)
        if not m or NOT_A_RESUME.search(line[:m.start()]) or VERDICT_NOT_A_RESUME.match(line[m.end():]):
            continue
        ids.append(m.group(1))
    return ids


_LINKS = {}


def resume_links(root, threads):
    """transcript id -> old folder, from the (local_…) session ids handoff-resume writes into each old folder's RESUMED.md.
    Kept per root for the same threads in one process: it walks the whole tree, and folder_for asks for every stray."""
    hit = _LINKS.get(root)
    if hit and hit[0] is threads:
        return hit[1]
    by_local = {t["local"]: tid for tid, t in threads.items() if t.get("local")}
    out = {}
    for folder in sorted(thread_folders(root), key=lambda f: (f.count(os.sep), f)):
        try:
            text = open(os.path.join(folder, "RESUMED.md"), encoding="utf-8").read()
        except OSError:
            continue
        for short in resumed_ids(text):
            hits = [tid for local, tid in by_local.items() if local.startswith(short)]
            if len(hits) == 1:
                out.setdefault(hits[0], folder)
    _LINKS[root] = (threads, out)
    return out


def _hide_name(folder, tid, known):
    """Rename a fenced or private thread's existing shared folder to private-<id>. Only with create, only when
    that name is free; children move with it, nothing is deleted. An older POINTER.md (it held the title, the fence word
    and the in-project path) is rewritten to the id-only form, and the paths it named go into the local RESUME.md, so a
    resume still finds the old in-project folder."""
    ids = read_ids(folder)
    key = (ids[0] if ids else tid)[:8]
    want = os.path.join(os.path.dirname(folder), f"private-{key}")
    if os.path.basename(folder) != os.path.basename(want) and not os.path.exists(want):
        os.rename(folder, want)
        for k, v in list(known.items()):
            if v == folder or v.startswith(folder + os.sep):
                known[k] = want + v[len(folder):]
        _LINKS.clear()
        folder = want
    _scrub_pointer(folder, private_key(None, folder) if HIDDEN_NAME.match(os.path.basename(folder)) else key)
    return folder


def _scrub_pointer(folder, key):
    """An old-style POINTER.md becomes the id-only form; its title and paths move to the local RESUME.md."""
    p = os.path.join(folder, "POINTER.md")
    try:
        text = open(p, encoding="utf-8").read()
    except OSError:
        return
    if text.startswith(f"# {hidden_title(key)}\n"):
        return
    tier = "fenced" if re.search(r"\bfenced thread\b", text, re.I) else "private"
    old_title = text.splitlines()[0].lstrip("# ").strip() if text.strip() else ""
    paths = [x for x in re.findall(r"`([^`\n]+)`", text) if x.startswith(("/", "~"))]
    os.makedirs(local_folder(key), exist_ok=True)
    rf = resume_file(key)
    have = open(rf, encoding="utf-8").read() if os.path.isfile(rf) else f"# {old_title or hidden_title(key)}\n\nLocal resume file for {hidden_title(key)} ({tier}). It stays on this Mac. Never copy it into a shared folder.\n"
    add = "".join(f"- `{x}`\n" for x in paths if x not in have)
    if add and EARLIER in have:
        have = have.rstrip("\n") + "\n" + add
    elif add:
        have = have.rstrip("\n") + (EARLIER + " before it was cut to the id (an older "
                                     "in-project folder is `<project>/.handoff-private/<title>/`):\n" + add)
    with open(rf, "w", encoding="utf-8") as f:
        f.write(have)
    kind = "Fenced thread: nothing from it is copied here." if tier == "fenced" else "Private thread: its full handoff stays outside this shared folder."
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"# {hidden_title(key)}\n\n{kind} Resume on this Mac only: read `{resume_file(key)}` first. "
                f"It holds the readable name and every path.\n")


def folder_for(root, threads, tid, create=True, _known=None, hide=None):
    """The thread's folder. An existing folder (found by .thread-id) always wins, so renames never move it.
    A thread resumed from an older one (listed in that folder's RESUMED.md) shares the older thread's folder, and that
    link also beats a stray folder (see stray()). Otherwise a new folder goes inside its parent's folder, named by title.
    A fenced or private thread's folder is named private-<first 8 of its id> instead, and an older one is renamed to
    that when `create` is set (fence words never reach shared files). `hide` overrides the fence check."""
    known = _known if _known is not None else id_folders(root)
    t = threads.get(tid)
    hide = bool(thread_tier(root, threads, tid, (), known)[0]) if hide is None else hide
    linked = resume_links(root, threads).get(tid) if tid not in known or stray(known[tid], tid) else None
    if tid in known and not (linked and known[tid] != linked):
        return _hide_name(known[tid], tid, known) if hide and create else known[tid]
    # A RESUMED.md link beats a stray folder the auto-backup made before the link was written.
    # The stray folder is left in place for the user to clear; nothing is moved or deleted.
    if linked:
        if create:
            add_id(linked, tid)
            known[tid] = linked
            if hide:
                linked = _hide_name(linked, tid, known)
        return linked
    title = f"private-{tid[:8]}" if hide else (t["title"] if t else tid[:8])
    parent = t.get("parent") if t else None
    base = folder_for(root, threads, parent, create, known) if parent in threads else root
    path = os.path.join(base, safe_name(title))
    if os.path.exists(path) and tid not in read_ids(path):
        path += f" ({tid[:8]})"
    if create:
        os.makedirs(path, exist_ok=True)
        add_id(path, tid)
        known[tid] = path
    return path


ENTRY = re.compile(r"^## (\d{4}-\d\d-\d\d \d\d:\d\d) · (.*?) · (.*?) · transcript ([0-9a-f]{8})", re.M)


def changelog(folder):
    """Entries in the folder's CHANGELOG.md and CHANGELOG-ARCHIVE.md: (epoch, account, title, transcript id prefix, text)."""
    out = []
    for name in ("CHANGELOG-ARCHIVE.md", "CHANGELOG.md"):
        try:
            text = open(os.path.join(folder, name), encoding="utf-8").read()
        except OSError:
            continue
        marks = list(ENTRY.finditer(text))
        for i, m in enumerate(marks):
            end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
            try:
                when = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M"))
            except ValueError:
                continue
            out.append((when, m.group(2), m.group(3), m.group(4), text[m.start():end].strip()))
    return sorted(out)


def last_handoff(folder, tid):
    """When this thread last wrote to its folder: its newest changelog entry, else HANDOFF.md if it is the folder's
    original thread, else None (a resumed thread's whole transcript is new since the last handoff)."""
    own = [e[0] for e in changelog(folder) if tid.startswith(e[3])]
    if own:
        return max(own)
    ids = read_ids(folder)
    hf = os.path.join(folder, "HANDOFF.md")
    if ids and ids[0] == tid and os.path.isfile(hf):
        return os.path.getmtime(hf)
    return None


def accounts_file(conf=None):
    """The optional ~/.config/handoff/accounts file as {account id or prefix: {"label": ..., "group": ...}}, or None
    when there is no file. Two forms: JSON, {"<account id>": {"label": "Personal", "group": "mine"}}, or the
    older lines like `1a2b3c4d = Personal` (labels only, no group). A file that can't be read counts as absent."""
    p = os.path.join(conf or CONFIG, "accounts")
    try:
        text = open(p, encoding="utf-8").read()
    except OSError:
        return None
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if isinstance(data, dict):
        return {str(k).strip(): (v if isinstance(v, dict) else {"label": str(v)}) for k, v in data.items() if str(k).strip()}
    out = {}
    for line in text.splitlines():
        key, _, name = line.partition("=")
        if key.strip() and name.strip() and not key.strip().startswith("#"):
            out[key.strip()] = {"label": name.strip()}
    return out


def account_info(account, conf=None):
    """The accounts-file entry for an account id (full id or a prefix of it as the key), else {}."""
    entries = accounts_file(conf) or {}
    if account:
        for key, v in entries.items():
            if account.startswith(key):
                return v
    return {}


def account_label(account, conf=None):
    """A friendly name for an account folder id: its label in ~/.config/handoff/accounts, else `account <8 chars>`."""
    name = str(account_info(account, conf).get("label") or "").strip()
    if name:
        return name
    return f"account {account[:8]}" if account else "account unknown"


SYMBOL = re.compile("[\u2190-\u2bff]")  # arrows, dingbats and other symbols: the desktop app can refuse a cwd holding one


def resume_cwd(path):
    """The `cwd` to start a resumed thread in: its own working folder when the path has no symbol character and
    exists, so it keeps its project memory, project settings and the PROGRESS.md checkpoint after a compaction.
    A path with a symbol character (the app can refuse those) or one that is gone falls back to the nearest folder above it, inside HOME,
    that has none and exists, else the default folder (~/Documents). The climb stops at HOME (a folder above it is never
    a project); HOME itself and / never count, so a thread started there gets the default; and an app scratch folder
    (the app deletes it with its session) counts as gone and gets the default, never the app's support folder above it.
    Returns (cwd, moved): moved is True when cwd is not the thread's own folder, so the brief must name the real
    working folder."""
    dev = os.path.join(HOME, "Documents")
    if not path:
        return dev, True
    p = os.path.expanduser(path).rstrip(os.sep) or os.sep
    if app_workspace(p):
        return dev, True
    homes = {HOME.rstrip(os.sep), os.path.realpath(HOME)}

    def is_home_or_root(q):
        return q in homes or os.path.realpath(q) in homes or os.path.realpath(q) == os.sep

    def inside_home(q):
        return any(x.startswith(h + os.sep) for x in (q, os.path.realpath(q)) for h in homes)

    def holds_home(q):  # HOME itself, /, or a folder above HOME such as /Users
        return is_home_or_root(q) or any(h.startswith(x.rstrip(os.sep) + os.sep)
                                         for x in (q, os.path.realpath(q)) for h in homes)

    def usable(q):  # an existing folder outside HOME (an external drive) stays usable
        return not SYMBOL.search(q) and os.path.isdir(q) and not holds_home(q)

    if usable(p):
        return p, False
    if not inside_home(p):
        return dev, True  # outside HOME: nothing above it is a project folder
    while True:
        up = os.path.dirname(p)
        if up == p or is_home_or_root(up):
            break
        p = up
        if usable(p):
            return p, True
    return dev, True


def resumed_elsewhere(folder, thread, threads=None):
    """True when another session resumed this thread, or someone marked it (fold, don't resume), in the folder's
    RESUMED.md. A thread resumed more than once shares one folder with its older selves, so only lines after its own
    count; counting older ones would hide threads still in use. Lines by its own children never count."""
    if not folder:
        return False
    try:
        lines = [l for l in open(os.path.join(folder, "RESUMED.md"), encoding="utf-8").read().splitlines() if l.strip()]
    except OSError:
        return False
    t = thread or {}
    own = t.get("local") or ""
    ids = [(RESUMED_LINK.findall(l) or [""])[0] for l in lines]
    mine = [i for i, x in enumerate(ids) if own and x and own.startswith(x)]
    kids, todo = set(), list(t.get("children") or ())
    while threads and todo:
        kid = threads.get(todo.pop())
        if kid and kid["local"] not in kids:
            kids.add(kid["local"])
            todo += kid["children"]
    later = ids[mine[-1] + 1:] if mine else ids
    return any(not (x and any(k.startswith(x) for k in kids)) for x in later)


def fence_lines():
    p = os.path.join(CONFIG, "fence")
    if not os.path.isfile(p):
        return []
    return [l.strip() for l in open(p, encoding="utf-8") if l.strip() and not l.startswith("#")]


def fence_terms():
    """Strict fence terms in ~/.config/handoff/fence (plain lines). A matching thread is regulated: nothing is copied."""
    return [l for l in fence_lines() if not l.lower().startswith(("private:", "handoff_path:"))]


def private_terms():
    """`private: <term>` lines in ~/.config/handoff/fence. A matching thread keeps its full handoff in its project
    folder; the handoff folder gets only POINTER.md."""
    return [l.split(":", 1)[1].strip() for l in fence_lines() if l.lower().startswith("private:") and l.split(":", 1)[1].strip()]


def hide_words(text):
    """Every fence and private term in text replaced by [fenced], with the whole word around it, any case: a glued term
    ("TermSite") goes too. The one choke point for every write under the
    shared folder, START-HERE and what scripts print."""
    for term in sorted({*fence_terms(), *private_terms()}, key=len, reverse=True):
        if term.strip():
            text = re.sub(r"\w*" + re.escape(term) + r"\w*", "[fenced]", text, flags=re.I)
    return text


def _hay(thread, extra_paths):
    return " ".join([thread.get("title", ""), thread.get("cwd", ""), *extra_paths]).lower() if thread else " ".join(extra_paths).lower()


def fenced(thread, extra_paths=()):
    hay = _hay(thread, extra_paths)
    return next((term for term in fence_terms() if term.lower() in hay), None)


def private(thread, extra_paths=()):
    """The private term a thread matches, unless a strict fence term matches too (strict wins)."""
    if fenced(thread, extra_paths):
        return None
    hay = _hay(thread, extra_paths)
    return next((term for term in private_terms() if term.lower() in hay), None)


TEMP_DIRS = ("/tmp", "/private/tmp", "/var/folders", "/private/var/folders")
APP_SCRATCH = re.compile(r"(^|/)scratch-\d{4}-\d{2}-\d{2}-[0-9a-f]{4,}(/|$)")
PROJECT_MARKS = ("PROGRESS.md", "CLAUDE.md", ".git", "buildplan", ".ledger")


def app_workspace(path):
    """True for a folder the desktop app made for a session and deletes with it: anything under the app's support
    folder, or a `scratch-<date>-<hex>` folder. Many sessions can share one."""
    if not path:
        return False
    p = os.path.realpath(path)
    support = os.path.realpath(os.path.join(HOME, "Library", "Application Support", "Claude"))
    return p == support or p.startswith(support + os.sep) or bool(APP_SCRATCH.search(p))


def project_root(path):
    """The nearest folder at or above path holding a project marker (PROGRESS.md, CLAUDE.md, .git, buildplan, .ledger),
    never the home folder or above it. None when there is none."""
    p = os.path.realpath(os.path.expanduser(path))
    if not os.path.isdir(p):
        p = os.path.dirname(p)
    home = os.path.realpath(HOME)
    while p and p not in (home, os.sep) and os.path.dirname(p) != p:
        if any(os.path.exists(os.path.join(p, m)) for m in PROJECT_MARKS):
            return p
        p = os.path.dirname(p)
    return None


def edited_projects(transcript, skip=()):
    """Project folders this transcript wrote to with Write, Edit or NotebookEdit, most edits first. Temp folders,
    ~/.claude, app workspaces and the `skip` folders don't count."""
    counts, cache = {}, {}
    home_claude = os.path.realpath(os.path.join(HOME, ".claude"))
    skip = tuple(os.path.realpath(s) for s in skip if s)
    home = os.path.realpath(HOME)
    try:
        f = open(transcript, "rb")
    except (OSError, TypeError):
        return []
    with f:
        for raw in f:
            if b'"file_path"' not in raw or b'"tool_use"' not in raw:
                continue
            try:
                content = (json.loads(raw).get("message") or {}).get("content")
            except ValueError:
                continue
            for b in content if isinstance(content, list) else []:
                if not (isinstance(b, dict) and b.get("type") == "tool_use" and b.get("name") in ("Write", "Edit", "NotebookEdit")):
                    continue
                fp = os.path.realpath(os.path.expanduser((b.get("input") or {}).get("file_path") or ""))
                if not fp.startswith(os.sep) or (fp.startswith(TEMP_DIRS) and not fp.startswith(home + os.sep)) or fp.startswith(home_claude + os.sep) \
                        or any(fp == s or fp.startswith(s + os.sep) for s in skip):
                    continue
                d = os.path.dirname(fp)
                if d not in cache:
                    cache[d] = project_root(d)
                if cache[d] and not app_workspace(cache[d]):
                    counts[cache[d]] = counts.get(cache[d], 0) + 1
    return [p for p, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


BUILD_FILE = re.compile(r"^(package\.json|wrangler\.(toml|json|jsonc)|netlify\.toml|vercel\.json|firebase\.json|_config\.ya?ml|"
                        r"mkdocs\.ya?ml|hugo\.(toml|ya?ml)|Makefile|\.eleventy\.js|eleventy\.config\.\w+|"
                        r"(astro|vite|next|svelte)\.config\.\w+|.*(build|deploy|publish)[^/]*\.(py|sh|zsh|js|mjs|cjs|ts|toml|json|ya?ml)|"
                        r"(?:[^/]*[_.-])?(gen|site|push|ship|sync|upload)(?:[_.-][^/]*)?\.(py|sh|zsh|js|mjs|cjs|ts|toml|json|ya?ml))$", re.I)
BUILD_SUBDIRS = ("scripts", "tools", "_tools", "bin", os.path.join(".github", "workflows"))
# A file that makes its folder a site root: everything under it may be published, so the private folder never goes there.
SITE_FILE = re.compile(r"^(wrangler\.(toml|json|jsonc)|netlify\.toml|vercel\.json|firebase\.json|CNAME|\.nojekyll|"
                       r"_headers|_redirects|_routes\.json|_config\.(ya?ml|toml)|mkdocs\.ya?ml|hugo\.(toml|ya?ml|json)|\.eleventy\.js|eleventy\.config\.\w+|"
                       r"(astro|vite|next|svelte|nuxt|gatsby|remix|docusaurus)\.config\.\w+)$", re.I)
# A package.json script value that runs a site tool or a deploy command. The script's name never counts, so a
# `build-voice` or `build` script that runs anything else is fine.
SITE_SCRIPT = re.compile(r"(?<![\w/.-])(next\s+(build|export|dev|start)|astro|vite|vitepress|vuepress|@11ty/eleventy|eleventy|"
                         r"hugo|jekyll|gatsby|nuxi?|svelte-kit|remix|docusaurus|mkdocs|hexo|zola|parcel|webpack|"
                         r"wrangler|netlify|vercel|surge|gh-pages|firebase\s+deploy|aws\s+s3\s+(sync|cp)|rsync|scp)(?![\w-])", re.I)
HUGO_CONFIG = re.compile(r"^config\.(toml|ya?ml|json)$", re.I)
PAGES_WORKFLOW = re.compile(r"upload-pages-artifact|deploy-pages|gh-pages|pages\s+deploy|netlify|vercel|surge|s3\s+sync|"
                            r"firebase\s+deploy", re.I)
SITE_DIRS = ("public", "static", "docs")
# A build or deploy file that publishes its own folder whole: `publish = "."`, `"public": "."`, `path: .`,
# `wrangler pages deploy .`, `aws s3 sync . s3://…`.
WHOLE_FOLDER = re.compile(r"""(?ix)
    \b(publish|publish_dir|publishdir|public|path|bucket|pages_build_output_dir|output_dir|outputdirectory|outdir|out_dir|
       destination|site_dir|dist_dir|build_dir)\b
        ["']?\s*[:=]\s*["']?\.\/?(?=["'\s,#}]|$)
  | \b(?:rsync|cp\s+-\w*[rR]\w*|scp\s+-\w*[rR]\w*|wrangler\s+pages\s+deploy|netlify\s+deploy|surge|firebase\s+deploy|
       aws\s+s3\s+sync|gh-pages|vercel)\b[^\n]*?(?:\s|=)(?:\.\/?|\*)(?=["'\s;]|$)""")
# `wrangler pages deploy` with no folder argument deploys from where it runs.
WRANGLER_DEPLOY = re.compile(r"\bwrangler\s+pages\s+deploy\b([^\n;&|]*)", re.I)
WRANGLER_VALUE_FLAGS = {"--project-name", "--branch", "--commit-hash", "--commit-message", "--env", "--config", "-c", "-e"}


def wrangler_no_folder(line):
    """True when a `wrangler pages deploy` on this line names no folder: every word after it is a flag or a flag's value."""
    m = WRANGLER_DEPLOY.search(line)
    if not m:
        return False
    words = m.group(1).replace('"', " ").replace("'", " ").split()
    i = 0
    while i < len(words):
        w = words[i]
        if not w.startswith("-"):
            return False
        i += 2 if (w in WRANGLER_VALUE_FLAGS and "=" not in w) else 1
    return True


def site_marker(d):
    """(file, line, why) when folder d is a site root, else None: a host or site-tool config, CNAME or .nojekyll, a
    package.json with a build or deploy script, a workflow that uploads pages, or index.html in a project root."""
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return None
    for n in names:
        if SITE_FILE.match(n):
            return os.path.join(d, n), 1, "a site root"
    low = {n.lower() for n in names}
    if low & {"index.html", "index.htm"} and (any(m in names for m in PROJECT_MARKS) or low & {"404.html", "_headers"}):
        return os.path.join(d, "index.html"), 1, "a site root (index.html in a project root or beside 404.html or _headers)"
    if os.path.isdir(os.path.join(d, "config", "_default")):
        return os.path.join(d, "config", "_default"), 1, "a site root (a Hugo config folder)"
    for n in names:
        f = os.path.join(d, n)
        if HUGO_CONFIG.match(n) and os.path.isfile(f) and os.path.getsize(f) < 1_000_000:
            try:
                lines = open(f, encoding="utf-8", errors="replace").read().splitlines()
            except OSError:
                lines = []
            i = next((i for i, l in enumerate(lines, 1) if re.search(r"\bbase_?url\b", l, re.I)), None)
            if i:
                return f, i, "a site root (a site config with baseURL)"
    pkg = os.path.join(d, "package.json")
    if "package.json" in names and os.path.isfile(pkg) and os.path.getsize(pkg) < 1_000_000:
        try:
            scripts = (json.load(open(pkg, encoding="utf-8", errors="replace")) or {}).get("scripts") or {}
        except (ValueError, OSError, AttributeError):
            scripts = {}
        for k, v in (scripts.items() if isinstance(scripts, dict) else []):
            if isinstance(v, str) and SITE_SCRIPT.search(v):
                return pkg, 1, f"a site root (script \"{k}\")"
    wf = os.path.join(d, ".github", "workflows")
    for n in (sorted(os.listdir(wf)) if os.path.isdir(wf) else []):
        f = os.path.join(wf, n)
        try:
            if os.path.isfile(f) and os.path.getsize(f) < 1_000_000:
                for i, line in enumerate(open(f, encoding="utf-8", errors="replace").read().splitlines(), 1):
                    if PAGES_WORKFLOW.search(line):
                        return f, i, "a site root (a workflow publishes pages)"
        except OSError:
            pass
    return None


def published_by(target, project):
    """(file, line, why) when `target` might be published, else None. Fail closed: every folder from the
    target up to the folder below home is checked, with no depth cap. It counts when a folder is a site root
    (site_marker), when target sits in public/, static/ or docs/ of a folder holding a build file, or when a build or
    deploy file publishes its own folder whole or names a folder between it and target (any case). The private
    folder's own name doesn't count, and nothing at or above the home folder is read. A false alarm only sends the
    handoff to the fallback folder, so the checks lean wide. `project` is kept for callers; the walk starts at target.
    Both the path as written and its real path are walked, so a symlink can't hide a site on either side."""
    written = os.path.normpath(os.path.abspath(os.path.expanduser(target)))
    for t in dict.fromkeys((written, os.path.realpath(written))):
        hit = _published_walk(t)
        if hit:
            return hit
    return None


def _published_walk(target):
    home = os.path.realpath(HOME)
    if not target.startswith(home + os.sep):
        home = os.path.normpath(os.path.abspath(HOME))
    d = target  # a plain index.html in the named folder or any parent refuses it, project marks or not
    while d and d != home and os.path.dirname(d) != d and not home.startswith(d + os.sep):
        for n in ("index.html", "index.htm"):
            if os.path.isfile(os.path.join(d, n)):
                return os.path.join(d, n), 1, "a site root (index.html)"
        d = os.path.dirname(d)
    d = os.path.dirname(target)
    while d and d != home and os.path.dirname(d) != d and not home.startswith(d + os.sep):
        hit = site_marker(d)
        if hit:
            return hit
        names = []
        for sub in ("",) + BUILD_SUBDIRS:
            folder = os.path.join(d, sub)
            try:
                names += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if BUILD_FILE.match(n)]
            except OSError:
                pass
        parts = os.path.relpath(target, d).split(os.sep)[:-1]
        if names and parts and parts[0].lower() in SITE_DIRS:
            return names[0], 1, f"{parts[0]}/ next to a build file"
        words = [c for c in parts if c != ".handoff-private" and len(c) >= 3]
        pats = [re.compile(r"(?<![\w.-])" + re.escape(w) + r"(?![\w-])", re.I) for w in words]
        for f in names:
            try:
                if not os.path.isfile(f) or os.path.getsize(f) > 1_000_000:
                    continue
                text = open(f, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if WHOLE_FOLDER.search(line) or wrangler_no_folder(line):
                    return f, i, "publishes its whole folder"
                hit = next((w for w, p in zip(words, pats) if p.search(line)), None)
                if hit:
                    return f, i, f"names {hit}/"
        d = os.path.dirname(d)
    return None


PRIVATE_RECORD = ".private-folder"
LOCAL_PRIVATE = os.path.join(HOME, ".claude", "handoffs-private")
HIDDEN_NAME = re.compile(r"^private-([0-9a-f]{8})$")


class Note(str):
    """A note with the paths in it (for the local RESUME.md) and `.short`, the same note with no path and no title,
    for anything shared or printed."""

    def __new__(cls, full, short):
        n = super().__new__(cls, full)
        n.short = short
        return n


def short(note):
    return getattr(note, "short", note)


def hidden(thread, extra_paths=()):
    """True for a fenced or private thread: its title and folders never reach shared files."""
    return bool(thread) and bool(fenced(thread, extra_paths) or private(thread, extra_paths))


def private_key(thread, shared=None):
    """The 8-hex id a private or fenced thread goes by in every shared file: the shared folder's `private-<id>` name
    when there is one (so sessions that resumed it share the key), else its transcript id."""
    m = HIDDEN_NAME.match(os.path.basename(shared or ""))
    return m.group(1) if m else ((thread or {}).get("id") or "")[:8] or "unknown"


def hidden_title(key):
    return f"private thread {key}"


def display_title(thread, extra_paths=(), shared=None):
    """The title to print or write anywhere shared: the id for a fenced or private thread, else the title."""
    return hidden_title(private_key(thread, shared)) if hidden(thread, extra_paths) else thread["title"]


def record_lines(key):
    """(folder, tier) from the local .private-folder record: the chosen folder on the first line, `tier: <tier>` below it.
    Either is None when the record doesn't hold it (an older record holds the folder only)."""
    try:
        lines = [l.strip() for l in open(os.path.join(local_folder(key), PRIVATE_RECORD), encoding="utf-8") if l.strip()]
    except OSError:
        return None, None
    tier = next((l.split(":", 1)[1].strip() for l in lines if l.lower().startswith("tier:")), None)
    return next((l for l in lines if not l.lower().startswith("tier:")), None), tier


def write_record(key, folder=None, tier=None):
    """Write the local .private-folder record, keeping what it already holds for anything not given."""
    old_folder, old_tier = record_lines(key)
    folder, tier = folder or old_folder, tier or old_tier
    os.makedirs(local_folder(key), exist_ok=True)
    with open(os.path.join(local_folder(key), PRIVATE_RECORD), "w", encoding="utf-8") as f:
        f.write((folder + "\n" if folder else "") + (f"tier: {tier}\n" if tier else ""))


def folder_hidden(folder, root=None):
    """'fenced' or 'private' when the shared folder, or a folder above it inside the shared root, is named private-<id>
    or holds POINTER.md (a resumed session with a plain title reads as hidden by its folder). Else None.
    The tier comes from the local .private-folder record and from POINTER.md; when either says fenced, or neither says
    anything, it is fenced (fail closed, so a strict fence is never read as private)."""
    if not folder:
        return None
    top = os.path.realpath(root) if root else None
    d = folder
    while True:
        p = os.path.join(d, "POINTER.md")
        if HIDDEN_NAME.match(os.path.basename(d)) or os.path.isfile(p):
            try:
                text = open(p, encoding="utf-8").read()
            except OSError:
                text = ""
            ids = read_ids(d)
            key = private_key(None, d) if HIDDEN_NAME.match(os.path.basename(d)) else (ids[0][:8] if ids else None)
            said = {record_lines(key)[1] if key else None,
                    "fenced" if re.search(r"\bfenced thread\b", text, re.I) else
                    "private" if re.search(r"\bprivate thread\b(?! [0-9a-f]{8}\b)", text, re.I) else None}
            return "private" if "private" in said and "fenced" not in said else "fenced"
        up = os.path.dirname(d)
        if not top or up == d or os.path.realpath(up) == top or not os.path.realpath(up).startswith(top + os.sep):
            return None
        d = up


def thread_tier(root, threads, tid, extra_paths=(), known=None, _seen=None):
    """(tier, term) for a thread: 'fenced' or 'private' by its title, working folder or extra paths (term set); else by a
    parent that is hidden (with or without a record here), or by its shared folder (term None); else (None, None)."""
    t = threads.get(tid)
    if not t:
        return None, None
    term = fenced(t, extra_paths)
    if term:
        return "fenced", term
    term = private(t, extra_paths)
    if term:
        return "private", term
    seen = (_seen or set()) | {tid}
    par = t.get("parent")
    if par in threads and par not in seen:
        tier = thread_tier(root, threads, par, (), known, seen)[0]
        if tier:
            return tier, None
    elif t.get("parent_title"):
        pt = {"title": t["parent_title"]}
        if fenced(pt) or private(pt):
            return ("fenced" if fenced(pt) else "private"), None
    if root:
        known = known if known is not None else id_folders(root)
        tier = folder_hidden(known.get(tid) or resume_links(root, threads).get(tid), root)
        if tier:
            return tier, None
    return None, None


def shown_title(root, threads, tid, known=None):
    """display_title for a thread by id: the id only when thread_tier calls it hidden."""
    t = threads.get(tid)
    if not t:
        return None
    if not thread_tier(root, threads, tid, (), known)[0]:
        return t["title"]
    known = known if known is not None else id_folders(root)
    return hidden_title(private_key(t, known.get(tid)))


def local_folder(key):
    """~/.claude/handoffs-private/<id>: on this Mac only, outside every synced folder. It holds RESUME.md (the readable
    name and the real paths), the .private-folder record and, when no `handoff_path:` line names a folder, the handoff."""
    return os.path.join(LOCAL_PRIVATE, key)


def resume_file(key):
    return os.path.join(local_folder(key), "RESUME.md")


def handoff_paths():
    """`handoff_path: <project folder> = <folder>` lines in the fence file: the only folders inside a project a private
    thread's content is written to."""
    out = []
    for l in fence_lines():
        if l.lower().startswith("handoff_path:") and "=" in l:
            proj, _, dest = l.split(":", 1)[1].partition("=")
            if proj.strip() and dest.strip():
                d = os.path.expanduser(dest.strip())
                out.append((os.path.realpath(os.path.expanduser(proj.strip())),
                            os.path.normpath(os.path.abspath(d)) if os.path.isabs(d) else d))
    return out


def handoff_roots():
    """The shared handoff folder and any other handoff folder beside it (a sibling named _HANDOFF* or holding
    START-HERE.md or INDEX.md), by the path as written and by its real path."""
    out = set()
    for r in (handoff_dir(),):
        for base in {os.path.normpath(r), os.path.realpath(r)}:
            out.add(base)
            up = os.path.dirname(base)
            try:
                names = os.listdir(up)
            except OSError:
                names = []
            for n in names:
                d = os.path.join(up, n)
                if os.path.isdir(d) and (n.upper().startswith("_HANDOFF") or os.path.isfile(os.path.join(d, "START-HERE.md"))
                                         or os.path.isfile(os.path.join(d, "INDEX.md"))):
                    out.add(d)
    return out


def refused_dest(dest):
    """Why a handoff_path destination can't be used, or None: it must start with / or ~ (a relative one would
    land wherever the script runs), and it must sit outside the shared handoff folder and any handoff folder beside it.
    A folder elsewhere in a synced drive is fine; sites are still refused by published_by."""
    if not os.path.isabs(dest):
        return "it is a relative path; start it with / or ~"
    roots = handoff_roots()
    for a in {os.path.normpath(dest), os.path.realpath(dest)}:
        if any(a == r or a.startswith(r.rstrip(os.sep) + os.sep) for r in roots):
            return "it is inside the shared handoff folder"
    return None


def private_place(thread, create=False, paths=(), shared=None, notes=None, tier=None):
    """Where a private or fenced thread's full handoff lives. Only a folder a
    `handoff_path: <project> = <folder>` line names is used inside a project: <folder>/<id>. The project is matched from
    the `paths` given, the working folder and the projects the transcript edited; none of them is ever used as a
    destination. A folder recorded by an earlier run counts only while a line still names it. The named folder is
    checked by published_by, as written and by its real path; a hit is refused with a 🔴 note. Anything else goes to
    ~/.claude/handoffs-private/<id>, unsynced, with a note. Returns dict(folder, key, local, project, named)."""
    notes = notes if notes is not None else []
    key = private_key(thread, shared)
    local = local_folder(key)
    record = os.path.join(local, PRIVATE_RECORD)
    old_record = os.path.join(shared, PRIVATE_RECORD) if shared else None
    if create and old_record and os.path.isfile(old_record) and not os.path.exists(record):
        os.makedirs(local, exist_ok=True)
        os.replace(old_record, record)  # 1.17.19 kept it in the shared folder; it holds a path, so it moves here
    home = os.path.realpath(HOME)
    named = handoff_paths()
    tried = set()

    def project_of(p):
        p = os.path.realpath(os.path.expanduser(p))
        return project_root(p) or (p if os.path.isdir(p) else None)

    def check(proj, dest):
        tried.add(dest)
        t = os.path.join(dest, key)
        why = refused_dest(dest)
        if why:
            pass
        elif app_workspace(dest) or app_workspace(os.path.realpath(dest)):
            why = "it is an app workspace, deleted with its session"
        else:
            pub = published_by(t, proj)
            if pub:
                why = f"it would be published ({pub[0]}:{pub[1]}, {pub[2]})"
        if why:
            notes.append(Note(f"🔴 the handoff_path folder {dest} was refused: {why}. Name an unpublished folder in "
                              f"~/.config/handoff/fence. Until then the handoff stays in {local}, on this Mac only.",
                              "🔴 the folder a handoff_path line names was refused (it would be published, is in the handoff folder, is relative "
                              "or is an app workspace), so the handoff stays in the local folder, on this Mac only. Details in RESUME.md."))
            return None
        return t

    def line_for(project):
        return next(((p, d) for p, d in named if project == p or project.startswith(p + os.sep)), None)

    chosen = project = None
    old = record_lines(key)[0] if named else None
    if old:
        hit = next(((p, d) for p, d in named if os.path.dirname(old) in (d, os.path.realpath(d))), None)
        if hit:
            project, chosen = hit[0], check(*hit)
    cands = [project_of(p) for p in paths or ()]
    if thread.get("cwd"):
        cands.append(project_of(thread["cwd"]))
    if not chosen and named:
        cands += edited_projects(find_transcript(thread["id"]) if thread.get("id") else None)
        for proj in cands:
            hit = line_for(proj) if proj and proj != home else None
            if hit and hit[1] not in tried:
                project, chosen = hit[0], check(*hit)
                if chosen:
                    break
    if not chosen:
        if not tried:
            notes.append(Note(f"🟠 no handoff_path line names a folder for this project, so the full handoff stays in "
                              f"{local}, on this Mac only (not synced). Add `handoff_path: <project folder> = <folder>` to "
                              f"~/.config/handoff/fence to keep it in the project.",
                              "🟠 no handoff_path line names a folder for this project, so the full handoff stays in the "
                              "local folder, on this Mac only (not synced)."))
        chosen = local
        project = next((p for p in cands if p and p != home and not app_workspace(p)), None)
    if create:
        os.makedirs(chosen, exist_ok=True)
        os.makedirs(local, exist_ok=True)
        ignores = [os.path.join(LOCAL_PRIVATE, ".gitignore")] if chosen == local else \
            [os.path.join(os.path.dirname(chosen), ".gitignore"), os.path.join(chosen, ".gitignore")]
        for ignore in ignores:
            if not os.path.exists(ignore):
                open(ignore, "w").write("*\n")
        if thread.get("id"):
            add_id(chosen, thread["id"])
        write_record(key, chosen, tier)
    elif tier:
        write_record(key, None, tier)  # the tier is kept even when no folder is made (a fenced thread), so a resumed
        # session reads it from here
    return dict(folder=chosen, key=key, local=local, project=project, named=chosen != local)


def private_folder(thread, create=False, paths=(), shared=None, notes=None):
    return private_place(thread, create, paths, shared, notes)["folder"]


def is_fallback(folder):
    """True for a folder under ~/.claude/handoffs-private: on this Mac only, outside any project."""
    return bool(folder) and os.path.realpath(folder).startswith(os.path.realpath(LOCAL_PRIVATE) + os.sep)


def checkpoint_for(project):
    """The project's PROGRESS.md, when there is one."""
    cp = os.path.join(project, "PROGRESS.md") if project else None
    return cp if cp and os.path.isfile(cp) else None


def digest_command(transcript, root=None):
    """The digest command with the full script path: the copy in the handoff folder when there is one, else this one."""
    here = os.path.dirname(os.path.abspath(__file__))
    script = os.path.join(root, "handoff_extract.py") if root and os.path.isfile(os.path.join(root, "handoff_extract.py")) \
        else os.path.join(here, "handoff_extract.py")
    return f'python3 -I "{script}" "{transcript}"'


SHARED_HANDOFF_FILES = ("HANDOFF.md", "SUMMARY.md", "CHANGELOG.md", "CHANGELOG-ARCHIVE.md", "RESUME-PROMPT.md", "AUTO-DIGEST*.md")


def private_leftovers(folder, local):
    """For a private thread: a warning when handoff files still sit in its shared folder. Never deletes or moves them.
    File names only, no paths: the full-handoff folder is named in RESUME.md."""
    left = sorted({os.path.basename(p) for pat in SHARED_HANDOFF_FILES for p in glob.glob(os.path.join(glob.escape(folder), pat))})
    if not left:
        return None
    return f"⚠ private thread has files in _HANDOFF: move them to the full-handoff folder RESUME.md names ({', '.join(left)})"


def thread_transcripts(folder, tid, transcript, root=None):
    """(id, transcript path, digest command) for every session in the shared folder's .thread-id, oldest first, with
    this one's at its place (or last). A path not found on this Mac says so."""
    ids = read_ids(folder) if folder and os.path.isdir(folder) else []
    ids = ids + ([tid] if tid not in ids else [])
    out = []
    for i in ids:
        p = transcript if i == tid else find_transcript(i)
        found = p and os.path.isfile(p)
        out.append((i, p if found else "(transcript not found on this Mac)", digest_command(p, root) if found else None))
    return out


def resume_text(thread, tier, term, place, transcript, checkpoint=None, digest=None, notes=(), transcripts=None):
    """RESUME.md, local only (~/.claude/handoffs-private/<id>/): the readable name, the fence line it matched and every
    real path, in resume order. POINTER.md in the shared folder points here by id. `transcripts` (from
    thread_transcripts) lists every session's transcript, oldest first, so a resumed session never drops the first one."""
    folder = place["folder"]
    steps = []
    if checkpoint:
        steps.append(f"Checkpoint first: `{checkpoint}` (this thread's section of it)")
    steps.append(f"Full handoff, in the folder a handoff_path line names: `{folder}`" if place["named"]
                 else f"Full handoff (local fallback, on this Mac only, not synced): `{folder}`")
    if transcripts and len(transcripts) > 1:
        steps.append("Transcripts, oldest first (one per session on this thread):" + "".join(
            f"\n   - `{p}` (session {i[:8]})" + (f"\n     Digest it, never read it whole: `{d}`" if d else "")
            for i, p, d in transcripts))
    else:
        steps.append(f"Transcript: `{transcript}`" + (f"\n   Digest it, never read it whole: `{digest}`" if digest else ""))
    match = (f"matches \"{f'private: {term}' if tier == 'private' else term}\" in ~/.config/handoff/fence" if term
             else "hidden by its shared folder or a hidden parent thread")
    return (f"# {thread['title']}\n\nLocal resume file for {hidden_title(place['key'])} ({tier}; {match}). "
            f"It stays on this Mac. Never copy it into a shared folder.\n\n"
            + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)) + "\n"
            + (f"\nWorking folder (start a resumed session there with start_session `cwd`; if it holds a symbol character, use the "
               f"nearest folder above it without one and name this one in the brief): `{thread['cwd']}`\n"
               if thread.get("cwd") else "")
            + ("\n" + "\n".join(str(n) for n in notes) + "\n" if notes else ""))


EARLIER = "\n\nEarlier locations, from the shared POINTER.md"


def with_earlier(path, text, own=True):
    """RESUME.md text with the earlier-locations block of the file already there carried over (_scrub_pointer wrote it).
    A session that resumed the thread (own=False) keeps the heading there too: the readable name of the first thread."""
    try:
        old = open(path, encoding="utf-8").read()
    except OSError:
        return text
    if not own and old.startswith("# "):
        text = old.split("\n", 1)[0] + "\n" + text.split("\n", 1)[1]
    i = old.find(EARLIER)
    return text if i < 0 or EARLIER in text else text.rstrip("\n") + old[i:]


def pointer_text(tier, place, notes=()):
    """POINTER.md in the shared folder: the id, the tier and the local RESUME.md, with no title, fence word or path that
    could hold one. Notes come in their short form."""
    where = ("the folder a handoff_path line names" if place["named"]
             else "the local fallback folder, on this Mac only (not synced)")
    kind = "Private thread: its full handoff" if tier == "private" else "Fenced thread: nothing from it is copied here. Its full handoff"
    note = "\n" + "\n".join(short(n) for n in notes) + "\n" if notes else ""
    return (f"# {hidden_title(place['key'])}\n\n{kind} stays in {where}. Resume on this Mac only: read "
            f"`{resume_file(place['key'])}` first. It holds the readable name and every path.\n" + note)


# Secrets. Every script that writes transcript-derived text passes it through redact().
REDACTED = "[REDACTED]"
_Q = "[\"'*_`]*"
# A label's separator: `:`, `=`, `is` or `is:`, then optional bold or quote marks and spaces.
_SEP = r"(\s*(?:[:=]|\bis\b:?)\s*)" + _Q + r"\s*"
# Words that say where a password lives, or what state it is in, rather than what it is.
_NOT_VALUE = (r"(?!\[|(?:none|n/?a|in|on|is|from|stored|see|kept|lives?|saved|manager|keychain|1password|vault|redacted|"
              r"required|reset|changed|set|wrong|correct|incorrect|now|the|same|still|not|expired|missing|empty|ok|"
              r"true|false|yes|no)\b)")
SECRET_RULES = [
    # A block with no END line runs to the next blank line or the end of the text.
    ("private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|(?=\n[ \t]*\n)|\Z)", re.S), None),
    ("password", re.compile(r"(?i)(?<![A-Za-z])(passwords?|passwd|passcodes?|passphrase|pass|pw)" + _Q + _SEP + _NOT_VALUE +
                            r"([^\s\"'`,;)\]]{3,})"), 3),
    ("PIN", re.compile(r"(?i)(?<![A-Za-z])(pin(?:\s*code)?)" + _Q + _SEP + r"(\d{4,8})\b"), 3),
    ("labelled key", re.compile(r"(?i)(?<![A-Za-z])([a-z_]*(?:api[ _-]?key|access[ _-]?key|secret|token|auth|credential)s?)" + _Q +
                                r"(\s*[:=]\s*)" + _Q + r"\s*" + _NOT_VALUE + r"([A-Za-z0-9+/=_.~-]{8,})"), 3),
    ("bearer token", re.compile(r"(?i)(\bBearer)(\s+)([A-Za-z0-9._~+/=-]{12,})"), 3),
    ("basic auth", re.compile(r"(?i)(authorization\s*:\s*basic)(\s+)([A-Za-z0-9+/=]{6,})"), 3),
    ("URL password", re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)([^\s@/]+)(?=@)"), 2),
    ("password flag", re.compile(r"(?i)(--pass(?:word|wd)?)(=|\s+)['\"]?(?!-)([^\s'\"]+)"), 3),
    ("password flag", re.compile(r"(\bsshpass\s+-p)(\s*)['\"]?([^\s'\"]+)"), 3),
    ("password flag", re.compile(r"(\b(?:mysql|mysqldump|mysqladmin|mariadb)\b[^\n|;&]*?\s-p)()([^\s'\"]+)"), 3),
    ("password flag", re.compile(r"(\bcurl\b[^\n|;&]*?\s(?:-u|--user)\s+['\"]?[^\s:'\"]+:)()([^\s'\"]+)"), 3),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"), None),
    ("API key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), None),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), None),
    ("Slack token", re.compile(r"\bxox[abposre]-[A-Za-z0-9-]{10,}"), None),
    ("AWS key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), None),
    ("Google key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), None),
]


def redact_words():
    """Literals from ~/.config/handoff/redact, one per line (# comments), redacted wherever they appear."""
    p = os.path.join(CONFIG, "redact")
    try:
        return [l.rstrip("\n") for l in open(p, encoding="utf-8") if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def _sub(rule, group, text):
    if group is None:
        return rule.sub(REDACTED, text)
    return rule.sub(lambda m: m.group(0)[:m.start(group) - m.start(0)] + REDACTED if m.group(group) != REDACTED else m.group(0), text)


def redact(text):
    """Text with passwords, keys, tokens, private keys and the user's listed words replaced by [REDACTED]."""
    if not text:
        return text
    for word in sorted(redact_words(), key=len, reverse=True):
        text = text.replace(word.strip(), REDACTED)
    for _, rule, group in SECRET_RULES:
        text = _sub(rule, group, text)
    return text


def secret_hits(text):
    """(line number, kind) for each secret shape in text. Never returns the value."""
    hits = []
    words = [w.strip() for w in redact_words()]
    for i, line in enumerate(text.splitlines(), 1):
        if any(w and w in line for w in words):
            hits.append((i, "listed word"))
        for kind, rule, group in SECRET_RULES:
            if kind == "private key":
                continue
            if any(group is None or m.group(group) != REDACTED for m in rule.finditer(line)):
                hits.append((i, kind))
    for m in SECRET_RULES[0][1].finditer(text):
        hits.append((text.count("\n", 0, m.start()) + 1, "private key"))
    return sorted(set(hits))


# Two Macs: each folder records the host and handoff home that last wrote it.
# One Mac can report itself under two names, so every folder
# looked foreign. The stamp now carries a short hash of the Mac's hardware id, compared first; the name is for display.
HOST_FILE = ".written-by"
HOST_NAMES = os.path.join(CONFIG, "host-names")  # every name this Mac has reported, one per line (local, never shared)


def host_name():
    return socket.gethostname().split(".")[0] or "unknown host"


def mac_id():
    """A 12-hex hash of this Mac's hardware UUID (IOPlatformUUID), cached in ~/.config/handoff/mac-id. Only the hash
    reaches the shared folder. HANDOFF_MAC_ID stands in for it (tests). Empty when it can't be read."""
    forced = os.environ.get("HANDOFF_MAC_ID")
    if forced is not None:
        return forced.strip()
    cache = os.path.join(CONFIG, "mac-id")
    try:
        got = open(cache, encoding="utf-8").read().strip()
        if re.fullmatch(r"[0-9a-f]{12}", got):
            return got
    except OSError:
        pass
    import hashlib, subprocess
    try:
        out = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True,
                             text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', out)
    if not m:
        return ""
    got = hashlib.sha256(m.group(1).encode()).hexdigest()[:12]
    try:
        os.makedirs(CONFIG, exist_ok=True)
        with open(cache, "w", encoding="utf-8") as f:
            f.write(got + "\n")
    except OSError:
        pass
    return got


def known_names():
    """This Mac's names in any case: the current one plus every one it stamped with before."""
    try:
        names = {l.strip().lower() for l in open(HOST_NAMES, encoding="utf-8") if l.strip()}
    except OSError:
        names = set()
    return names | {host_name().lower()}


def remember_name():
    """Add this Mac's current name to HOST_NAMES once, so an older stamp under that name still reads as this Mac."""
    name = host_name()
    try:
        have = {l.strip().lower() for l in open(HOST_NAMES, encoding="utf-8")} if os.path.isfile(HOST_NAMES) else set()
        if name.lower() not in have:
            os.makedirs(CONFIG, exist_ok=True)
            with open(HOST_NAMES, "a", encoding="utf-8") as f:
                f.write(name + "\n")
    except OSError:
        pass


def stamp_host(folder, root):
    remember_name()
    try:
        with open(os.path.join(folder, HOST_FILE), "w", encoding="utf-8") as f:
            f.write(f"{host_name()}\t{root}\t{time.strftime('%Y-%m-%d %H:%M')}\tmac:{mac_id()}\n")
    except OSError:
        pass


def other_host(folder):
    """(host, handoff home, time) when another Mac wrote this folder last, else None. A stamp with a hardware hash is
    judged by it alone; an older stamp by its name, against every name this Mac has stamped with (any case)."""
    try:
        cells = open(os.path.join(folder, HOST_FILE), encoding="utf-8").readline().rstrip("\n").split("\t")
    except OSError:
        return None
    if not cells or not cells[0]:
        return None
    stamped = next((c[4:] for c in cells[3:] if c.startswith("mac:")), "")
    mine = mac_id()
    if stamped and mine:
        return None if stamped == mine else (cells + ["", "", ""])[:3]
    if cells[0].lower() not in known_names():
        return (cells + ["", "", ""])[:3]
    return None


def nested_children(root, folder):
    """Thread folders whose nearest enclosing thread folder is `folder` (their first transcript id, folder path)."""
    out = []
    for f, ids in thread_folders(root).items():
        if not f.startswith(folder + os.sep):
            continue
        up = os.path.dirname(f)
        while up != folder and not os.path.isfile(os.path.join(up, ID_FILE)):
            up = os.path.dirname(up)
        if up == folder:
            out.append((ids[0], f))
    return sorted(out, key=lambda x: x[1])


def age(ts):
    if not ts:
        return "unknown"
    d = (time.time() - ts) / 86400
    return f"{d * 24:.0f}h ago" if d < 1 else f"{d:.0f}d ago"
