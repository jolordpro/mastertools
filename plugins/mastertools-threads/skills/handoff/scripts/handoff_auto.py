#!/usr/bin/env python3
"""Auto-backup: refresh a thread's AUTO-DIGEST.md after a turn. Runs from an async Stop hook and uses no plan usage.

Off unless ~/.config/handoff/auto exists (create it to opt in on a machine).
Reads the hook's JSON on stdin (session_id is the transcript id). Throttled to once per 30 minutes per thread.
Skips threads without a desktop session record and transcripts under 150 KB.
A fenced (regulated) thread gets only POINTER.md: nothing from its transcript is copied.
A private thread (`private: <term>` in the fence file) keeps its backup in the folder a `handoff_path:` line names
(<folder>/<id>/), else in ~/.claude/handoffs-private/<id>/ on this Mac only. Both tiers get a shared folder
named private-<id> holding only POINTER.md, with no title or fence word, and a local RESUME.md.
Every file written passes through the secret redactor (handoff_common.redact); every file under the shared folder
also passes through hide_words, the one choke point for fence words.
The digest opens with a "Where it stands" block from the thread's own checkpoint (handoff_checkpoint.py), when
it has one, so a resume on the other account starts from the thread's step, not the transcript's tail.

The stamp (~/.cache/handoff/stamps/<id>) is written only after the backup was written: a run
that fails leaves the old stamp, so the daily sweep tries again. A lock file next to it (<id>.run) keeps two runs on one
thread apart. A digest that could not be made never replaces a good AUTO-DIGEST with an error note.
Its file time is the time of the transcript's last line when the run started, so the sweep can tell a later
turn the throttle skipped from one the backup covered.

Manual run: handoff_auto.py <transcript id> [--force]   exits 1 when the backup failed (the sweep counts it).
From the Stop hook it always exits 0, so a backup never breaks a session.
"""
import datetime as dt, json, os, re, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import handoff_checkpoint  # noqa: E402
from handoff_common import (CONFIG, checkpoint_for, hide_words, digest_command, find_transcript, folder_for, handoff_dir,  # noqa: E402
                            load_threads, pointer_text, host_name, id_folders, private_place, private_leftovers, read_ids, redact,
                            resume_file, resume_text, short, shown_title, stamp_host, thread_tier,
                            thread_transcripts, with_earlier)

THROTTLE = 30 * 60
LOCK_STALE = 10 * 60  # a run lock older than this was left by a run that died
MIN_BYTES = 150_000
STAMPS = os.path.join(os.path.expanduser("~"), ".cache", "handoff", "stamps")
TAIL = 512 * 1024
CONVERSATION = ("user", "assistant", "attachment")  # line types that are part of a turn


class Failed(Exception):
    """The backup could not be written; nothing good was replaced."""


def last_activity(tr):
    """Time of the transcript's last timestamped conversation line (user, assistant, attachment). A file's change time lies: a sync or backup tool can touch
    many files at once and make idle threads look active. Falls back to the change time when no line in the tail has a timestamp."""
    try:
        with open(tr, "rb") as f:
            f.seek(max(0, os.path.getsize(tr) - TAIL))
            lines = f.read().splitlines()
    except OSError:
        return 0
    for raw in reversed(lines):
        if b'"timestamp"' not in raw:
            continue
        try:
            rec = json.loads(raw)
            # Only conversation lines count: Claude Code writes a timestamped stop-hook summary
            # after the Stop hooks finish, which is always newer than the backup's stamp, so the sweep redid most
            # backups the hook had just made.
            if rec.get("type") not in CONVERSATION:
                continue
            ts = rec.get("timestamp")
            return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
        except (ValueError, AttributeError, TypeError):
            continue
    return os.path.getmtime(tr)


def main():
    force = "--force" in sys.argv
    ids = [a for a in sys.argv[1:] if not a.startswith("--")]
    if ids:
        tid, cwd = ids[0], ""
    else:
        try:
            hook = json.load(sys.stdin)
        except ValueError:
            return
        tid, cwd = hook.get("session_id", ""), hook.get("cwd", "")
    if not tid or not (force or os.path.exists(os.path.join(CONFIG, "auto"))):
        return
    os.makedirs(STAMPS, exist_ok=True)
    stamp = os.path.join(STAMPS, tid)
    if not force and os.path.exists(stamp) and time.time() - os.path.getmtime(stamp) < THROTTLE:
        return
    transcript = find_transcript(tid)
    if not transcript or (not force and os.path.getsize(transcript) < MIN_BYTES):
        return
    threads = load_threads()
    t = threads.get(tid)
    if not t:
        return
    lock = stamp + ".run"
    try:  # claim this run before the slow part, so overlapping hooks skip
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        if time.time() - os.path.getmtime(lock) < LOCK_STALE:
            return
        open(lock, "w").close()  # left over by a run that died: take it over
    # The stamp carries the time of the transcript's last line as this run starts, not the time it
    # ends: a turn that ends while the backup runs, or one the throttle above skips, is newer than the stamp, so
    # the daily sweep still backs it up.
    covered = last_activity(transcript) or time.time()
    try:
        backup(tid, cwd, t, threads, transcript)
        open(stamp, "w").close()  # only now: the backup is on disk
        os.utime(stamp, (covered, covered))
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


def backup(tid, cwd, t, threads, transcript):
    root = handoff_dir()
    # Hidden by its own title or folders, by a hidden parent, or by its shared folder (private-<id> or POINTER.md), so a
    # resumed session with a plain title never writes content under the shared folder.
    known = id_folders(root)
    tier, term = thread_tier(root, threads, tid, [cwd], known)
    fence = tier == "fenced"
    secret = tier == "private"
    folder = folder_for(root, threads, tid, _known=known, hide=bool(tier))
    # A folder shared with sessions that resumed it keeps one backup per session, so two accounts never overwrite each other.
    digest_name = "AUTO-DIGEST.md" if read_ids(folder)[:1] == [tid] else f"AUTO-DIGEST-{tid[:8]}.md"
    if fence or secret:
        notes = []
        # Fenced: only the local RESUME.md is written; a named folder is made only when there is content for it.
        place = private_place(t, bool(secret), (), folder, notes, tier)
        leftovers = private_leftovers(folder, place["folder"]) if secret else None  # private: warn only, never delete or move
        if leftovers:
            notes.append(leftovers)
        if notes:
            sys.stderr.write(hide_words("handoff_auto: " + "\n".join(short(n) for n in notes) + "\n"))
        if fence:
            p = os.path.join(folder, digest_name)
            if os.path.exists(p):
                os.remove(p)
        os.makedirs(place["local"], exist_ok=True)
        rf = resume_file(place["key"])
        keep(rf, with_earlier(rf, resume_text(t, tier, term, place, transcript, checkpoint_for(place["project"]),
                                              digest_command(transcript, root), notes,
                                              thread_transcripts(folder, tid, transcript, root)),
                         read_ids(folder)[:1] in ([], [tid])))
        keep(os.path.join(folder, "POINTER.md"), pointer_text(tier, place, notes), root)
        stamp_host(folder, root)
        if not secret:
            return
        folder = place["folder"]
    digest = run([sys.executable, "-I", os.path.join(HERE, "handoff_extract.py"), transcript], 240, strict=True)
    written = re.search(r"^## Files written.*?\n(.*?)(?=^## )", digest, re.S | re.M)
    dirs = []
    for p in re.findall(r"(/[^\n`]+)", written.group(1) if written else ""):
        d = os.path.dirname(p.strip())
        if d not in dirs and not d.startswith(("/private/tmp", "/tmp")):
            dirs.append(d)
    live = run([sys.executable, "-I", os.path.join(HERE, "handoff_live.py"), "--no-apps", "--thread", tid,
                "--paths", *(dirs[:12] or [cwd or t["cwd"]])], 60)
    parent = shown_title(root, threads, t["parent"], known) if t["parent"] in threads else t.get("parent_title")
    head = (f"# Auto-backup: {t['title']}\n\n"
            f"Made by a script after a turn, with no model involved. A handoff written by the thread itself (HANDOFF.md), "
            f"when present, is the better source.\n\n"
            f"- Updated: {time.strftime('%Y-%m-%d %H:%M')}\n- Transcript: `{transcript}`\n- Transcript id: {tid}\n"
            f"- Written on: {host_name()} · handoff home `{root}`\n"
            f"- Desktop session: {t['local']} (reference only)\n- Parent: {parent or 'none'}\n- Folder it works in: `{t['cwd']}`\n\n")
    write(os.path.join(folder, digest_name), head + where_it_stands(tid, cwd, root, known, t) + live.strip() +
          "\n\n---\n\n" + digest, root)
    stamp_host(folder, root)


def where_it_stands(tid, cwd, root, known, t):
    """The thread's own checkpoint as a block for the top of the digest, or nothing. It passes through write(), so the
    redactor runs on it, and hide_words too when the digest sits under the shared folder."""
    try:
        loc = handoff_checkpoint.locate(tid, cwd, root, known, t)
        p, text = handoff_checkpoint.current(loc, tid)
    except Exception:  # the backup goes on without it
        return ""
    body = handoff_checkpoint.now_section(text or "")
    if not p or not body:
        return ""
    body = re.sub(r"^## Now\b.*\n?", "", body, count=1).strip() or body
    return (f"## Where it stands\n\nFrom the thread's own checkpoint, written "
            f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(p)))}:\n\n"
            f"{handoff_checkpoint.capped(body, 'CHECKPOINT.md')}\n\n")


def run(cmd, timeout, strict=False):
    """A helper script's output. With strict (the digest), a failed or empty run raises Failed, so the old good backup
    stays; otherwise (the live check) a note stands in for the output."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        if strict:
            raise Failed(f"could not run {os.path.basename(cmd[2])}: {e}")
        return f"(could not run {os.path.basename(cmd[2])}: {e})\n"
    if strict and (r.returncode != 0 or not r.stdout.strip()):
        raise Failed(f"{os.path.basename(cmd[2])} exited {r.returncode} with "
                     f"{'no output' if not r.stdout.strip() else 'an error'}")
    return r.stdout


def clean(path, text, root=None):
    """The redactor on every file; hide_words too on anything under the shared folder (one choke point)."""
    text = redact(text)
    if root and os.path.realpath(path).startswith(os.path.realpath(root).rstrip(os.sep) + os.sep):
        text = hide_words(text)
    return text


def keep(path, text, root=None):
    """Write only when the text changed: an unchanged file keeps its date, so the roll-up can tell when it last moved."""
    if not os.path.isfile(path) or open(path, encoding="utf-8").read() != clean(path, text, root):
        write(path, text, root)


def write(path, text, root=None):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(clean(path, text, root))
    os.replace(tmp, path)


if __name__ == "__main__":
    by_hand = any(not a.startswith("--") for a in sys.argv[1:])  # the sweep or the user; the Stop hook passes no id
    try:
        main()
    except Exception as e:  # a backup must never break a session
        sys.stderr.write(hide_words(f"handoff_auto: {e}\n"))
        sys.exit(1 if by_hand else 0)
