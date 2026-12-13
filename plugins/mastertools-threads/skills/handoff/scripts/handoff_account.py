#!/usr/bin/env python3
"""Account-switch nudge. Runs from hooks/hooks.json at session start.

Finds the account this session runs under, compares it with the last account seen on this Mac
(~/.config/handoff/last-account; for an account with a group, the last account of that group, kept in the file's
`groups` records), and on a change prints one notice: how many top-level threads from the old account
were active in the 30 days before the switch and are not resumed yet, and an offer to pick which ones to resume
with handoff-resume. Once per switch; prints nothing otherwise and never fails the session.

The account: $CLAUDE_CODE_ACCOUNT_UUID, which the app sets for each session; only when that is missing, the
account folder holding the newest desktop session record (a guess).
Only an attended desktop session shows the notice: a routine, a side session or `claude -p` records the switch
but leaves the notice for the next session the user is at. A lock file makes two sessions starting together show it once.
With ~/.config/handoff/accounts holding groups ({"<account id>": {"label": "Personal", "group": "mine"}}), threads
are offered across a switch only between accounts of the same group; without the file every switch offers them.
Titles of private and fenced threads print as their id only.

Off unless ~/.config/handoff/auto exists (the same opt-in as the auto backup).

Usage: handoff_account.py            (reads the hook JSON on stdin; prints the notice or nothing)
       handoff_account.py --status   (prints the saved state, writes nothing)
       handoff_account.py --scope    (lists the work threads the last switch offers, costliest first, writes nothing;
                                      handoff-resume step 1 uses it; scheduled runs and resume runs are counted only)
       handoff_account.py --scope --all   (the same, with scheduled runs and resume runs listed and labelled)
       handoff_account.py --pick     (every offered thread with what its start brief needs, the ones with their own
                                      checkpoint and recent work marked recommended; read-only)
       handoff_account.py --pick --poll   (the same as checkbox polls for AskUserQuestion, one JSON line each)
       handoff_account.py --keep     (JSON: the projects that can be kept on both accounts, and which are; read-only)
       handoff_account.py --keep <transcript id> on|off   (keep a project on both accounts, or stop)
Tests: HANDOFF_ACCOUNT=<account id> stands in for the detected account (it wins over everything);
       HANDOFF_CONFIG=<dir> for ~/.config/handoff; HANDOFF_ATTENDED=1 or 0 forces the attended-session check.
"""
import glob, json, math, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from handoff_common import (RECORDS, account_info, account_label, accounts_file, find_transcript, handoff_dir,  # noqa: E402
                            hide_words, id_folders, load_threads, read_ids, resume_cwd, resume_links, resumed_elsewhere,
                            shown_title, stray, thread_tier)

CONF = os.environ.get("HANDOFF_CONFIG") or os.path.join(os.path.expanduser("~"), ".config", "handoff")
STATE = os.path.join(CONF, "last-account")
LOCK = STATE + ".lock"
# Projects that come back after a switch without
# asking: a JSON list of transcript ids (project_ids), written by --keep.
KEEP = os.path.join(CONF, "keep-both")
KEEP_SHOWN = 20  # projects --keep lists besides the ticked ones
# The one window for the nudge, the resume scope and the daily sweep.
LIVE_DAYS = 30
# A thread may still be open on the other account. A switch
# closes this Mac's sessions on the old account, so only a thread active AFTER the switch may still be open. The old
# test (active in the last 6 hours) left out exactly the threads the user was in at the switch.
# A thread quieter than this before the switch is offered but not recommended.
PICK_DAYS = 7
# Notes a thread writes itself, in its handoff folder. Its auto-backup (AUTO-DIGEST) counts only when these are older.
NOTES = ("HANDOFF.md", "CHANGELOG.md")
# A session whose first ask was to resume threads: the run itself is never offered back.
RESUME_ASK = re.compile(r"handoff-resume|resume (?:my|main|the|all|these)?\b[^.\n]{0,40}\bthreads?\b|"
                        r"resume from (?:the )?handoff|pick up where the other account", re.I)
# In the first ask itself it must be the request, at the start: a message that only complains about a resume run
# is a work thread about it.
RUN_ASK = re.compile(r"(?:\s|<[^>]*>|/?[a-z-]+:|/|(?:please|ok(?:ay)?|now|hey|hi|can you|could you|go ahead and)\b[\s,]*)*(?:"
                     + RESUME_ASK.pattern + ")", re.I)
LOCK_STALE = 60  # seconds: a lock older than this was left by a session that died mid-way


def current_account():
    """HANDOFF_ACCOUNT (tests), else the app's CLAUDE_CODE_ACCOUNT_UUID, else a guess: the account folder holding the
    newest session record. A new session's record exists (createdAt) before its start hook runs, but its
    cliSessionId is filled in seconds later, so matching on the id never works."""
    for var in ("HANDOFF_ACCOUNT", "CLAUDE_CODE_ACCOUNT_UUID"):
        if os.environ.get(var, "").strip():
            return os.environ[var].strip()
    newest, best = 0, None
    for f in glob.glob(os.path.join(RECORDS, "*", "*", "local_*.json")):
        try:
            m = os.path.getmtime(f)
        except OSError:
            continue
        if m > newest:
            newest, best = m, f.split(os.sep)[-3]
    return best


def attended():
    """True in a desktop session the user is at: CLAUDE_CODE_ENTRYPOINT is claude-desktop and
    CLAUDE_CODE_SESSION_ATTENDED is 1, for whichever of the two the host sets. A host that sets neither (older
    versions, tests) counts as attended, as before. HANDOFF_ATTENDED=1 or 0 forces it."""
    forced = os.environ.get("HANDOFF_ATTENDED")
    if forced in ("0", "1"):
        return forced == "1"
    entry, att = os.environ.get("CLAUDE_CODE_ENTRYPOINT"), os.environ.get("CLAUDE_CODE_SESSION_ATTENDED")
    return (entry is None or entry == "claude-desktop") and (att is None or att == "1")


def load_state():
    """The saved state, or {} when it is missing. A broken file (bad JSON, or not an object) also reads as {}, so the
    next save replaces it instead of every later start failing on it."""
    try:
        with open(STATE, encoding="utf-8") as fh:
            s = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(s, dict):
        return {}
    if not valid(s):
        return {}
    groups = s.get("groups")
    if groups is not None:  # a broken group record is dropped alone; the rest of the state stays
        s["groups"] = {g: r for g, r in groups.items() if isinstance(r, dict) and valid(r)} if isinstance(groups, dict) else {}
    return s


def valid(r):
    """Wrong types read as broken: a text `at` or a numeric account made offered() raise, and the
    notice never showed again. So do NaN, Infinity and a far-future time."""
    at = r.get("at")
    if at is not None and (isinstance(at, bool) or not isinstance(at, (int, float))
                           or not math.isfinite(at) or not 0 <= at < 1e11):
        return False
    return not any(r.get(k) is not None and not isinstance(r.get(k), str) for k in ("account", "from"))


def save_state(s):
    tmp = f"{STATE}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(s, fh)
    os.replace(tmp, STATE)


def take_lock(wait=2.0):
    """Create the lock file atomically (O_EXCL), so only one starting session reads and writes the state at a time.
    Waits up to `wait` seconds for another session, then gives up (returns False) whatever the lock is.

    A lock older than LOCK_STALE was left by a session that died, and is taken over safely: it is
    first renamed to a name only this process uses, and only the session whose own rename moved that same stale file
    goes on to create a new lock, so two sessions starting at once can't both take it over. A lock that can't be moved
    (a locked file, say) is waited on like a live one until `wait` runs out, never spun on."""
    end = time.time() + wait
    while True:
        try:
            os.close(os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            return True
        except OSError:
            pass  # a lock is there, or the folder can't be written: both wait, then give up
        try:
            seen = os.stat(LOCK)
        except OSError:
            seen = None  # gone already, or unreadable: wait a moment and try again
        if seen is not None and time.time() - seen.st_mtime > LOCK_STALE and take_over(seen):
            continue
        if time.time() >= end:
            return False
        time.sleep(0.05)


def take_over(seen):
    """Move the stale lock `seen` aside under a name only this process uses. True when the file moved is that same
    stale lock, so the caller may create a new one. When another session took it over first and this rename caught
    its fresh lock instead, the fresh lock is put back (link, which never replaces a lock already there)."""
    aside = f"{LOCK}.stale.{os.getpid()}.{time.time_ns()}"
    try:
        os.rename(LOCK, aside)
    except OSError:
        return False  # another session moved it first, or it can't be moved
    try:
        got = os.stat(aside)
    except OSError:
        return False
    # Same file = same device, inode AND modification time: Linux reuses a freed inode number at once,
    # so a fresh lock made after the stale one was removed can carry the stale lock's inode.
    if (got.st_dev, got.st_ino, got.st_mtime_ns) != (seen.st_dev, seen.st_ino, seen.st_mtime_ns):
        try:
            os.link(aside, LOCK)
        except OSError:
            pass
        try:
            os.remove(aside)
        except OSError:
            pass
        return False
    for drop in (os.remove, os.rmdir):
        try:
            drop(aside)
            break
        except OSError:
            continue
    return True


def same_group(old, new):
    """Whether threads may be offered from account `old` to account `new`. Without groups in the accounts file
    (or with no file) every switch may; once either account has a group, both must have the same one, so a detour
    through an account outside the group never offers its threads, or the user's, across."""
    g_old, g_new = group_of(old), group_of(new)
    if not g_old and not g_new:
        return True
    return bool(g_old) and g_old == g_new


def group_of(account):
    """The account's group as text, or None. A group written as a number, list or object in the accounts file is
    kept as its JSON text, so it still works as a key in the state file and still matches only itself."""
    g = account_info(account, CONF).get("group") if account else None
    if not g:
        return None
    return (g.strip() or None) if isinstance(g, str) else json.dumps(g, sort_keys=True)


def switch_record(s, account=None):
    """The record a switch is judged by: for an account with a group, its group's own record (s["groups"][group]),
    so a session on an account of another group in between (main, then work, then spare) doesn't hide the
    main-to-spare switch; without a group, the top-level state. `account`
    is the session's own account (for --scope), else the last account seen on this Mac."""
    g = group_of(account or s.get("account"))
    return (s.get("groups") or {}).get(g) or s if g else s


def top_of(threads, tid):
    seen = {tid}
    while threads[tid]["parent"] in threads and threads[tid]["parent"] not in seen:
        tid = threads[tid]["parent"]
        seen.add(tid)
    return tid


def first_ask(tid):
    """The first thing typed in a thread: the first user line of its transcript (read from the top, 256 KB at most)."""
    tr = find_transcript(tid)
    if not tr:
        return ""
    try:
        with open(tr, encoding="utf-8", errors="replace") as fh:
            head = fh.read(262144).splitlines()
    except OSError:
        return ""
    for line in head:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("type") != "user" or row.get("isMeta") or row.get("isCompactSummary"):
            continue
        c = (row.get("message") or {}).get("content")
        if isinstance(c, list):
            c = " ".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
        if isinstance(c, str) and c.strip():
            return c
    return ""


def kind(t):
    """What a thread is, for the resume scope: 'scheduled run' (its record names a
    scheduled task), 'resume run' (its first ask was to resume threads), else 'work'."""
    if t.get("scheduled"):
        return "scheduled run"
    if RESUME_ASK.search(t.get("title", "")) or RUN_ASK.match(own_words(first_ask(t["id"]))[:ASK_HEAD]):
        return "resume run"
    return "work"


# Only the head of the ask counts, after app notes are dropped. A work thread's brief
# that mentions /handoff-resume in passing is not a resume run.
ASK_HEAD = 300
APP_NOTE = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
BRIEF = re.compile(r"^\s*Background \(from the session that started this one\)", re.I)


def own_words(ask):
    """The first ask without the app's notes; empty for a brief another session wrote (always a work thread)."""
    ask = APP_NOTE.sub("", ask).lstrip()
    return "" if BRIEF.match(ask) else ask


def offered(s, threads=None, every=False):
    """The top-level threads the switch in state `s` offers: each tree with a thread on the old account that was
    active in the LIVE_DAYS before the switch, unarchived, shown by its top thread (children come back with their
    parent), and not resumed yet (a RESUMED.md line in its folder from another session). Newest first.
    Scheduled runs and resume runs are left out unless `every` is set.
    Returns (root, threads, known, tops)."""
    old, since = s.get("from"), (s.get("at") or time.time()) - LIVE_DAYS * 86400
    return open_tops(lambda t: t["account"] == old and t["last"] >= since, threads, every)


def open_tops(want, threads=None, every=False):
    """The top threads of every tree holding an unarchived thread that `want` accepts; see offered()."""
    threads = threads if threads is not None else load_threads()
    root = handoff_dir()
    known = id_folders(root) if os.path.isdir(root) else {}
    for tid, folder in (resume_links(root, threads) if known else {}).items():
        if tid not in known or stray(known[tid], tid):  # a resumed thread's folder, before a backup wrote its id there
            known[tid] = folder
    kinds = {}

    def kind_of(x):
        if x not in kinds:
            kinds[x] = kind(threads[x])
        return kinds[x]

    def top(x):
        """The top thread, climbing parents, but never into a resume run or a scheduled run: a thread one of those
        started is work of its own (an earlier resume run can start them, and the whole tree would then read
        as a resume run and never be offered)."""
        seen = {x}
        while threads[x]["parent"] in threads and threads[x]["parent"] not in seen:
            if kind_of(threads[x]["parent"]) != "work":
                break
            x = threads[x]["parent"]
            seen.add(x)
        return x

    tops = set()
    for tid, t in threads.items():
        if not t["archived"] and want(t):
            x = top(tid)
            if not threads[x]["archived"]:
                tops.add(x)
    tops = [x for x in tops if not resumed_elsewhere(known.get(x), threads[x], threads)]
    if not every:
        tops = [x for x in tops if kind_of(x) == "work"]
    tops.sort(key=lambda x: -threads[x]["last"])
    return root, threads, known, tops


def title(root, threads, tid, known):
    """The title as every shared listing shows it: the id only for a private or fenced thread, and the fence
    words masked on the rest."""
    return hide_words(shown_title(root, threads, tid, known) or tid[:8])


def when(ts):
    return time.strftime("%b %d %H:%M", time.localtime(ts)) if ts else "an unknown time"


def scope():
    """--scope: the threads the last switch offers, one line each, biggest transcript first (a first guess at the
    costliest to redo; handoff-resume judges the real order). Each line carries its label (work or private), its
    transcript id (handoff_tree.py takes it) and, for a thread active after the switch, a warning that it may
    still be open on the other account. Scheduled runs and resume runs are counted, not listed; --all lists them
    too, labelled."""
    s = switch_record(load_state(), current_account())  # by this session's account: a work session since doesn't hide it
    if not s.get("from"):
        print("No account switch recorded on this Mac: handoff-resume has no switch scope, so it reads START-HERE whole.")
        return
    every = "--all" in sys.argv
    root, threads, known, tops = offered(s, every=True)
    if not same_group(s["from"], s.get("account")):
        tops = []
    kinds = {tid: kind(threads[tid]) for tid in tops}
    hidden = {tid: thread_tier(root, threads, tid, (), known)[0] for tid in tops}
    left_out = {k: sum(1 for v in kinds.values() if v == k) for k in ("scheduled run", "resume run")}
    shown = tops if every else [x for x in tops if kinds[x] == "work"]
    work = sum(1 for x in shown if kinds[x] == "work")
    private_n = sum(1 for x in shown if kinds[x] == "work" and hidden[x])
    print(f"Switch from {account_label(s['from'], CONF)} to {account_label(s.get('account'), CONF)} at "
          f"{when(s.get('at'))}, window {LIVE_DAYS} days: {work} top-level threads not resumed yet "
          f"(work threads; {private_n} of them private, listed by id), account {s['from']}.")
    if any(left_out.values()):
        print(("Listed below too" if every else "Left out (--all lists them)") + ": "
              + ", ".join(f"{n} {k}s" for k, n in left_out.items() if n) + ".")

    size = transcript_size
    now = time.time()
    for tid in sorted(shown, key=lambda x: -size(x)):
        t = threads[tid]
        label = "private" if hidden[tid] and kinds[tid] == "work" else kinds[tid]
        if hidden[tid]:  # its paths sit in its local RESUME.md, never in a printed line
            where = "cwd: see its local RESUME.md"
        else:
            cwd, moved = resume_cwd(t["cwd"])
            where = f"cwd: {cwd}" + (f" (works in {t['cwd'] or 'an unknown folder'}: name it in the brief)" if moved else "")
        hours = (now - t["last"]) / 3600
        live = (f" · ⚠ active {hours:.1f} h ago, after the switch: may still be open on "
                f"{account_label(s['from'], CONF)}; ask before resuming") if open_after(s, t) else ""
        print(hide_words(f"- [{label}] {title(root, threads, tid, known)} · transcript {tid} · {size(tid) / 1e6:.1f} MB · "
                         f"active {when(t['last'])} · {len(t['children'])} children · {where}{live}"))


def transcript_size(tid):
    """Bytes in the thread's transcript: a first guess at how costly it is to redo (0 when it can't be found)."""
    tr = find_transcript(tid)
    try:
        return os.path.getsize(tr) if tr else 0
    except OSError:
        return 0


def open_after(s, t):
    """A thread on the old account that was active after the switch may still be open there (another Mac or the
    web). One active only before it was closed by the switch on this Mac."""
    return bool(s.get("at")) and t["last"] > s["at"]


def tree_open(s, threads, tid):
    """open_after for a thread or any child that would come back with it: a child still open on the old account would
    get a second copy."""
    return open_after(s, threads[tid]) or any(
        open_after(s, threads[x]) and threads[x]["account"] == s.get("from") and not threads[x]["archived"]
        for x in below(threads, tid))


def below(threads, tid):
    """Every thread under this one."""
    seen, todo = set(), list(threads[tid]["children"])
    while todo:
        x = todo.pop()
        if x in threads and x not in seen and x != tid:
            seen.add(x)
            todo += threads[x]["children"]
    return seen


def picks(s, now=None):
    """Every work thread the switch `s` offers, for the checkbox poll.
    Recommended are those that 1) have their own
    CHECKPOINT.md (handoff_checkpoint), 2) were active in the PICK_DAYS before the switch and 3) are not open elsewhere
    (not active after the switch; resumed ones are never offered). Newest first in both lists.
    Returns (root, threads, known, picked, left): picked is a list of tids, left a list of (tid, reason)."""
    from handoff_checkpoint import current as ck_current, locate as ck_locate
    now = time.time() if now is None else now
    root, threads, known, tops = offered(s)
    if not same_group(s.get("from"), s.get("account")):
        tops = []
    since = (s.get("at") or now) - PICK_DAYS * 86400
    picked, left = [], []
    for tid in tops:
        t = threads[tid]
        if tree_open(s, threads, tid):
            left.append((tid, "may still be open on the other account"))
        elif t["last"] < since:
            left.append((tid, f"quiet more than {PICK_DAYS} days before the switch"))
        elif not ck_current(ck_locate(tid, t.get("cwd") or "", root, known, thread=t), tid)[0]:
            left.append((tid, "no checkpoint of its own"))
        else:
            picked.append(tid)
    return root, threads, known, picked, left


def project_ids(tid, known):
    """Every transcript id of a thread's project, the first one first: the ids in its handoff folder and the threads
    linked to it. A resumed thread has a new id but shares the folder, and a renamed or moved folder keeps its ids, so a
    tick follows the project."""
    folder = known.get(tid)
    if not folder:
        return [tid]
    return list(dict.fromkeys(read_ids(folder) + [x for x, f in known.items() if f == folder] + [tid]))


def resumed_below(threads, tid, known):
    """Threads under this one that another session already resumed or someone marked: its parent must not start them."""
    return sorted(x for x in below(threads, tid) if resumed_elsewhere(known.get(x), threads[x], threads))


def copied(threads, tid):
    """Whether this thread, or one under it, was copied to another account's Terminal: it may be open there, and the desktop records don't say so."""
    return any(glob.glob(os.path.join(os.path.expanduser("~"), ".claude-accounts", "*", "projects", "*", glob.escape(x) + ".jsonl"))
               for x in {tid} | {x for x in below(threads, tid) if not threads[x]["archived"]})


def plain_title(t):
    return re.sub(r"[\W_]+", " ", t["title"]).strip().lower()


def kept_threads(s, threads, known, tops, ticked):
    """(kept, notes): the offered threads to start without asking, and for every other one that a tick touches, why it
    is asked about instead. Starting unasked needs certainty: the switch must have ended on this session's own account,
    nothing of it may still be open on the other one or in Terminal, the tick must clearly mean this thread, and it needs
    a handoff folder, where its new session writes that it was resumed."""
    kept, notes = [], {}
    here = s.get("account") == current_account()
    folders = [known.get(x) for x in tops]
    running = {plain_title(t) for t in threads.values()  # on this account since the switch: likely its new session
               if t["account"] == s.get("account") and not t["archived"] and open_after(s, t)}
    for x in tops:
        ids = ticked.intersection(project_ids(x, known))
        if not ids:
            if any(ticked.intersection(project_ids(c, known)) for c in below(threads, x) if not threads[c]["archived"]):
                notes[x] = "brings back a project you keep on both accounts"
            continue
        names = {plain_title(threads[i]) for i in ids if i in threads}
        if not here or tree_open(s, threads, x):
            notes[x] = "kept on both accounts"
        elif not known.get(x):
            notes[x] = "kept on both accounts, but it has no handoff folder yet"
        elif plain_title(threads[x]) in running:
            notes[x] = "kept on both accounts, but a thread with its name already runs here"
        elif copied(threads, x):
            notes[x] = "kept on both accounts, but it was moved and may be open in Terminal"
        elif folders.count(known[x]) > 1 or (x not in ids and plain_title(threads[x]) not in names):
            notes[x] = "shares notes with a project you keep on both accounts"
        else:
            kept.append(x)
    return kept, notes


def load_keep():
    """The transcript ids kept on both accounts (empty when the file is missing or broken)."""
    try:
        with open(KEEP, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return set()
    return {x for x in data if isinstance(x, str)} if isinstance(data, list) else set()


def shared_account(account):
    """Whether another account has this one's group: only then can a project be kept on both."""
    g = group_of(account)
    return bool(g) and sum(group_of(k) == g for k in accounts_file(CONF) or {}) > 1


def keepable(ticked):
    """(root, threads, known, tids): every open project on an account that shares its group, newest first, one thread
    each. Ticked projects running under another thread are listed too, so they can be unticked."""
    since, ok = time.time() - LIVE_DAYS * 86400, {}

    def ours(t):
        if t["account"] not in ok:
            ok[t["account"]] = shared_account(t["account"])
        return ok[t["account"]]

    def want(t):
        return ours(t) and t["last"] >= since

    root, threads, known, tops = open_tops(want)
    inner = [x for x, t in threads.items() if x not in tops and not t["archived"] and want(t) and kind(t) == "work"
             and ticked.intersection(project_ids(x, known)) and not resumed_elsewhere(known.get(x), t, threads)] if ticked else []
    out, seen = [], set()
    for tid in sorted(tops + inner, key=lambda x: -threads[x]["last"]):
        first = project_ids(tid, known)[0]
        if ours(threads[tid]) and first not in seen:  # a quiet top thread with an active child still comes back
            seen.add(first)
            out.append(tid)
    return root, threads, known, out


def keep(args):
    """--keep: the list, newest first (hidden threads by id); --keep <transcript id> on|off changes one."""
    ticked = load_keep()
    root, threads, known, projects = keepable(ticked)
    if args:
        ids = next((i for i in (project_ids(x, known) for x in projects) if args[0] in i), None)
        if len(args) != 2 or args[1] not in ("on", "off") or not ids:
            print(json.dumps({"error": "That project can't be kept on both accounts."}))
            return
        ticked = ticked | {args[0]} if args[1] == "on" else ticked - set(ids)
        os.makedirs(CONF, exist_ok=True)
        tmp = f"{KEEP}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(sorted(ticked), fh)
        os.replace(tmp, KEEP)
    rows, plain = [], 0
    for tid in projects:
        on = bool(ticked.intersection(project_ids(tid, known)))
        plain += not on
        if on or plain <= KEEP_SHOWN:
            rows.append({"id": tid, "title": title(root, threads, tid, known), "keep": on, "last": threads[tid]["last"]})
    print(json.dumps({"threads": rows}, ensure_ascii=False))


def newest_notes(root, threads, tid, known):
    """(path, time) of the newest notes a thread left: its checkpoint or a file in its handoff folder, so
    no thread is resumed from an old digest and sent to redo work its newer notes call done."""
    from handoff_checkpoint import current as ck_current, locate as ck_locate
    t, folder = threads[tid], known.get(tid)
    def newest(paths):
        dated = [(os.path.getmtime(x), x) for x in paths if x and os.path.isfile(x)]
        return max(dated)[::-1] if dated else (None, 0)

    own = newest([ck_current(ck_locate(tid, t.get("cwd") or "", root, known, thread=t), tid)[0]]
                 + [os.path.join(folder, n) for n in NOTES if folder])
    auto = newest([os.path.join(folder, "AUTO-DIGEST.md")] if folder else [])
    # the auto-backup is rewritten after the thread stops, so its date says little: it wins only when the thread
    # itself worked on for a day past its own notes
    return auto if auto[0] and (not own[0] or min(auto[1], t["last"]) > own[1] + 86400) else own


def in_groups(items, size):
    """Split into groups of at most `size`, never leaving one item alone (a poll question needs 2 options)."""
    out = [items[i:i + size] for i in range(0, len(items), size)]
    if len(out) > 1 and len(out[-1]) == 1:
        out[-1].insert(0, out[-2].pop())
    return out


def pick_polls(threads, chosen, left, name, notes=None):
    """The checkbox polls: every offered thread is one option, recommended ones first. AskUserQuestion holds at most 4
    questions of 2 to 4 options, so more than 16 threads take a second poll."""
    if not chosen and not left:
        return [{"questions": [{
            "question": "No thread from the other account is waiting to be resumed. Look through the full list?",
            "header": "Resume", "multiSelect": False,
            "options": [{"label": "Choose which", "description": "See every handed-off thread and pick by hand."},
                        {"label": "Not now", "description": "Start nothing; the threads stay listed in START-HERE."}]}]}]
    labels = [name(tid) for tid in chosen] + [name(tid) for tid, _ in left]
    opts = []
    for (tid, why), label in zip([(x, None) for x in chosen] + left, labels):
        kids = len(threads[tid]["children"])
        opts.append({"label": label if labels.count(label) == 1 else f"{label} ({tid[:8]})",
                     "description": ("" if why else "(Recommended) ") + f"used {when(threads[tid]['last'])}"
                     + (f", brings back {kids} child thread{'s' if kids != 1 else ''}" if kids else "")
                     + (f", {why}" if why else "") + (f", {notes[tid]}" if notes and tid in notes else "")})
    if len(opts) == 1:
        opts.append({"label": "Start nothing", "description": "It stays listed in START-HERE to resume later."})
    groups = in_groups(opts, 4)
    qs = []
    for i, g in enumerate(groups, 1):
        n = f" ({i} of {len(groups)})" if len(groups) > 1 else ""
        qs.append({"question": f"Start which threads?{n} Tick the ones to start now. Skip this question, or type "
                               "\"none\" under Other, to start none of these.",
                   "header": f"Resume {i}" if n else "Resume", "multiSelect": True, "options": g})
    return [{"questions": qs[i:i + 4]} for i in range(0, len(qs), 4)]


def pick():
    """--pick: every offered thread with what its start brief needs, recommended ones first. --poll prints the
    AskUserQuestion polls instead, one JSON line each. Read-only. Hidden threads print as their id."""
    s = switch_record(load_state(), current_account())
    if not s.get("from"):
        print("No account switch recorded on this Mac: nothing to pre-pick; handoff-resume reads START-HERE whole.")
        return
    root, threads, known, chosen, left = picks(s)
    if not same_group(s["from"], current_account()):  # a session on an account outside the group is offered nothing
        chosen, left = [], []
    kept, notes = kept_threads(s, threads, known, chosen + [x for x, _ in left], load_keep())
    chosen, left = [x for x in chosen if x not in kept], [(x, why) for x, why in left if x not in kept]

    def name(tid):
        return title(root, threads, tid, known)

    if "--poll" in sys.argv:
        if kept and not chosen and not left:
            print("No poll to show: every thread offered is kept on both accounts.")
            return
        for poll in pick_polls(threads, chosen, left, name, notes):
            for q in poll["questions"]:
                q["question"] = hide_words(q["question"])
                q["options"] = [{k: hide_words(v) for k, v in o.items()} for o in q["options"]]
            print(json.dumps(poll, ensure_ascii=False))
        return
    print(f"{len(kept) + len(chosen) + len(left)} threads offered, {len(chosen)} recommended (own checkpoint, active in the "
          f"{PICK_DAYS} days before the switch, not open elsewhere)"
          + (f", {len(kept)} kept on both accounts (start these without asking)." if kept else "."))
    for tid, why in [(x, None) for x in kept + chosen] + left:
        t = threads[tid]
        if thread_tier(root, threads, tid, (), known)[0]:
            where = "cwd and newest notes: see its local RESUME.md"
        else:
            cwd, moved = resume_cwd(t["cwd"])
            folder = known.get(tid)
            newest, at = newest_notes(root, threads, tid, known)
            where = f"cwd: {cwd}" + (f" (works in {t['cwd'] or 'an unknown folder'}: name it in the brief)" if moved
                                     else "") + (f" · folder: {folder}" if folder else "") \
                + (f" · newest notes: {newest} ({when(at)})" if newest else " · newest notes: none, read its transcript")
        done = resumed_below(threads, tid, known)
        if done:
            where += " · already resumed, don't start again: " + ", ".join(f"{name(x)} ({x})" for x in done)
        print(hide_words(f"- [{'keep' if tid in kept else 'offered' if why else 'recommended'}] {name(tid)} · transcript {tid} · "
                         f"{transcript_size(tid) / 1e6:.1f} MB · active {when(t['last'])} · {len(t['children'])} children · "
                         f"{where}" + (f" · {why}" if why else "") + (f" · {notes[tid]}" if tid in notes else "")))


def main():
    if "--keep" in sys.argv:
        keep(sys.argv[sys.argv.index("--keep") + 1:])
        return
    if "--pick" in sys.argv:  # read-only, like --scope
        pick()
        return
    if "--status" in sys.argv:
        print(json.dumps(load_state()))
        return
    if "--scope" in sys.argv:  # read-only, so it works without the opt-in too
        scope()
        return
    if not os.path.isfile(os.path.join(CONF, "auto")):
        return
    try:
        hook = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        hook = {}
    if not isinstance(hook, dict) or hook.get("source") not in (None, "startup"):
        return
    cur = current_account()
    if not cur:
        return
    if not take_lock():
        return  # another session is starting right now and handles the switch
    try:
        notice = check(cur)
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass
    if notice:
        print(notice)


def check(cur):
    """Record a switch from any session (so it is never missed); spend the notice only in an attended one.
    The top-level state is the last account seen on this Mac. An account with a group also keeps its group's own
    record, the last account of that group, and a switch is judged by that record, so a detour through another
    group's account neither offers its threads nor hides a switch inside the group."""
    s = load_state()
    now = time.time()
    g = group_of(cur)
    groups = s.get("groups") if isinstance(s.get("groups"), dict) else {}
    if g and g not in groups and s.get("account"):  # first run with groups: carry the older state over
        if group_of(s["account"]) == g:
            groups[g] = {k: s.get(k) for k in ("account", "from", "at", "shown")}
        elif s.get("from") and group_of(s["from"]) == g:  # it was written after a detour: main, then work
            groups[g] = {"account": s["from"], "from": None, "at": s.get("at"), "shown": True}
    if s.get("account") != cur:
        old = s.get("account")
        s = {"account": cur, "from": old, "at": now, "shown": old is None}
    if g:
        r = groups.get(g)
        if not r or r.get("account") != cur:  # a switch inside the group, or the group's first account
            prev = r.get("account") if r else None
            r = {"account": cur, "from": prev, "at": now, "shown": prev is None}
            groups[g] = r
        s["shown"] = True  # the group's record decides; the top level is only the last account seen
        rec = r
    else:
        rec = s
    if groups:
        s["groups"] = groups
    save_state(s)
    if rec.get("shown") or not rec.get("from"):
        return None
    if not same_group(rec["from"], cur):
        rec["shown"] = True  # accounts in different groups: nothing to offer, ever, for this switch
        save_state(s)
        return None
    if not attended():
        return None
    root, threads, known, tops = offered(rec)
    rec["shown"] = True
    save_state(s)
    if not tops:
        return None
    names = "; ".join(title(root, threads, t, known) for t in tops[:6]) + ("; ..." if len(tops) > 6 else "")
    kept, _ = kept_threads(rec, threads, known, tops, load_keep())
    if kept:  # ticked projects never wait behind a poll; the skill starts them, then polls for the rest
        ask = ("Before other work, run Skill(mastertools-threads:handoff-resume) now, without asking first: it starts the "
               f"{len(kept)} kept on both accounts ({'; '.join(title(root, threads, t, known) for t in kept[:6])}"
               f"{'; ...' if len(kept) > 6 else ''}), then offers the user the rest as checkboxes. "
               "It takes this switch as its scope (handoff_account.py --scope). Shown once per switch.")
    else:
        ask = ("Before other work, offer the user a poll, first option \"Pick threads to resume (Recommended)\": on "
               "yes, run Skill(mastertools-threads:handoff-resume); it takes this switch as its scope (handoff_account.py --scope). "
               "Other option \"Not now\": every thread stays listed in START-HERE for later. Shown once per switch.")
    return hide_words(
        f"Account switch: this session runs on {account_label(cur, CONF)}; the last session on this Mac "
        f"{'in its group of accounts ' if g else ''}ran on {account_label(rec['from'], CONF)}. "
        f"The switch was at {when(rec['at'])}, window {LIVE_DAYS} days: "
        f"{len(tops)} top-level threads from there were active in the {LIVE_DAYS} days before it and are not resumed "
        f"yet ({names}). {ask}")


if __name__ == "__main__":
    if "--scope" in sys.argv or "--status" in sys.argv:
        main()  # run by hand or by a skill: an error should show
    else:
        try:
            main()
        except Exception:  # a start hook never fails the session
            pass
