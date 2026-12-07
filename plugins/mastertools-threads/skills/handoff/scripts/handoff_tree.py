#!/usr/bin/env python3
"""Show a thread's place in the thread tree, its folder, and the signals used to judge how to resume it.

Usage:
  handoff_tree.py <transcript id | local_ id | title words>   the thread and every thread under it
                  (words that match several titles list them with their ids, exit 2)
  handoff_tree.py --active-days N                             every thread active in the last N days, as trees
  handoff_tree.py --tidy                                      move child folders inside their parent's folder
Options: --create (make missing folders), --dir <handoff folder>, --paths <project folder>... (where a private or
fenced thread worked, when its working folder is an app workspace)

Signals per thread: the working folder and the `cwd` to resume it in (its own folder unless that has a symbol character or is gone;
hidden threads keep theirs in RESUME.md), transcript size, compactions, last activity, children (session records plus thread folders
nested inside its folder), fenced (regulated: nothing copied), private (full handoff in the folder a
`handoff_path:` line names, else on this Mac only), and a warning when another Mac wrote the folder last.
A fenced or private thread is shown by its id only (`private thread <id>`, folder `private-<id>`): its title, fence word
and paths sit in the local RESUME.md the line names. Pass the id, or private-<id>, to show one. --create stamps the folder with this Mac's name.
Mode per thread: WRITE (no handoff in its folder yet) or UPDATE (one exists: add a changelog entry, refresh the stale
parts), with the --since value for handoff_extract.py so an update reads only what is new.
"""
import os, shutil, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handoff_common import (HIDDEN_NAME, account_label, age, changelog, checkpoint_for, digest_command, display_title,  # noqa: E402
                            find_transcript, folder_for, handoff_dir, hide_words, host_name, id_duplicates, id_folders,
                            last_handoff, load_threads, nested_children, other_host, private_place, private_leftovers,
                            pointer_text, read_ids, redact, resolve, resume_cwd, resume_file, resume_text, short, shown_title, stamp_host,
                            subtree, thread_folders, thread_tier, thread_transcripts, title_matches, with_earlier)

args = sys.argv[1:]


def opt(name, default=None):
    if name in args:
        i = args.index(name)
        val = args[i + 1] if i + 1 < len(args) else default
        del args[i:i + 2]
        return val
    return default


def flag(name):
    if name in args:
        args.remove(name)
        return True
    return False


root = handoff_dir(opt("--dir"))
create = flag("--create")
tidy = flag("--tidy")
days = opt("--active-days")
paths = []
if "--paths" in args:
    i = args.index("--paths")
    j = i + 1
    while j < len(args) and not args[j].startswith("--"):
        j += 1
    paths = args[i + 1:j]
    del args[i:j]
threads = load_threads()


def compactions(path):
    n, tail = 0, b""
    with open(path, "rb") as f:
        while chunk := f.read(1 << 22):
            buf = tail + chunk
            n += buf.count(b'"isCompactSummary":true')
            tail = buf[-40:]
            n -= tail.count(b'"isCompactSummary":true')
    return n


def line(tid, depth, known):
    t = threads[tid]
    tr = find_transcript(tid)
    size = f"{os.path.getsize(tr) / 1e6:.1f} MB, {compactions(tr)} compactions" if tr else "transcript not found"
    # Hidden by title or folder, by a hidden parent, or by its shared folder (private-<id> or POINTER.md).
    tier_, term = thread_tier(root, threads, tid, (), known)
    fence = tier_ == "fenced"
    secret = tier_ == "private"
    folder = folder_for(root, threads, tid, create, known, hide=bool(tier_))
    pad = "  " * depth
    flags = " · ARCHIVED" if t["archived"] else ""
    flags += " · FENCED: nothing copied" if fence else ""
    nested = [(i, f) for i, f in nested_children(root, folder) if i not in t["children"]] if os.path.isdir(folder) else []
    shown = folder
    if (fence or secret) and not HIDDEN_NAME.match(os.path.basename(folder)):
        shown = "(the shared folder still has its readable name; rerun with --create to rename it to private-<id>)"
    out = (f"{pad}- {shown_title(root, threads, tid, known) if tier_ else display_title(t, shared=folder)}{flags}\n{pad}  transcript {tid} · {account_label(t['account'])} · {size} · "
           f"active {age(t['last'])} · {len(t['children']) + len(nested)} children\n"
           f"{pad}  folder: {shown}{'' if os.path.isdir(folder) else ' (not created yet)'}")
    if not tier_:  # a hidden thread's paths sit in its local RESUME.md only
        cwd, moved = resume_cwd(t["cwd"])
        out += (f"\n{pad}  working folder: {t['cwd'] or 'unknown'} · start_session cwd: {cwd}"
                + (" (not its own folder: it has a symbol character or is gone, so name the working folder in the brief)" if moved else ""))
    for i, f in nested:
        out += f"\n{pad}  nested folder (child with no session-record link): {os.path.basename(f)} · transcript {i[:8]}"
    extra = [f for f in dupes.get(tid, []) if f != folder]
    if extra:
        out += (f"\n{pad}  ⚠ this thread's id is also in the .thread-id of: " + "; ".join(extra)
                + ". Using the folder above. Remove the id from the others if they are not this thread's.")
    host = other_host(folder)
    if host:
        out += (f"\n{pad}  ⚠ written by another Mac last: {host[0]} at {host[2]}, handoff home {host[1]}. This is {host_name()}. "
                f"Check that Mac's copy is not newer before resuming here.")
    if create and os.path.isdir(folder):
        stamp_host(folder, root)
    if secret or fence:
        notes = []
        place = private_place(t, create, paths, folder, notes, tier_)
        shared_folder = folder
        where = ("the folder a handoff_path line names" if place["named"]
                 else "the local fallback folder, on this Mac only (not synced)")
        tier = "PRIVATE" if secret else "FENCED"
        out += (f"\n{pad}  {tier}: the full handoff goes in {where}. Read {resume_file(place['key'])} for the folder, "
                f"the checkpoint and the transcript; the shared folder gets only POINTER.md"
                + ("" if secret else " and a SUMMARY.md with no content") + ". Never print or copy the title or paths.")
        for n in notes:
            out += f"\n{pad}  {short(n)}"
        warning = private_leftovers(folder, place["folder"]) if secret and os.path.isdir(folder) else None
        if warning:
            out += f"\n{pad}  {warning}"
        if create:
            tr_path = tr or "(transcript not found on this Mac)"
            p = resume_file(place["key"])
            text = redact(with_earlier(p, resume_text(t, tier.lower(), term, place, tr_path, checkpoint_for(place["project"]),
                                                      digest_command(tr, root) if tr else None, notes,
                                                      thread_transcripts(shared_folder, tid, tr, root)),
                                       read_ids(shared_folder)[:1] in ([], [tid]) if os.path.isdir(shared_folder) else True))
            if not os.path.isfile(p) or open(p, encoding="utf-8").read() != text:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(text)
            if os.path.isdir(shared_folder):
                # The id-only POINTER.md marks the shared folder hidden and names its tier (without it a
                # strict fence read as private).
                pp, ptext = os.path.join(shared_folder, "POINTER.md"), pointer_text(tier.lower(), place, notes)
                if not os.path.isfile(pp) or open(pp, encoding="utf-8").read() != ptext:
                    with open(pp, "w", encoding="utf-8") as f:
                        f.write(ptext)
        folder = place["folder"]
    if os.path.isfile(os.path.join(folder, "HANDOFF.md")):
        since = last_handoff(folder, tid)
        entries = changelog(folder)
        shared = len(read_ids(folder)) - 1
        out += (f"\n{pad}  mode: UPDATE · {len(entries)} changelog entries · shared with {shared} other session(s) · "
                + (f"--since {time.strftime('%Y-%m-%dT%H:%M', time.gmtime(since))}Z" if since else "whole transcript is new"))
    else:
        out += f"\n{pad}  mode: WRITE (no HANDOFF.md yet)"
    return out


if tidy:
    # A folder moves only by its original thread's parent. A resumed thread's parent is the resume session,
    # so following it would pull the folder out of place.
    moved = 0
    for path, ids in sorted(thread_folders(root).items(), key=lambda kv: kv[0].count(os.sep)):
        known = id_folders(root)
        path = known.get(ids[0], path)
        t = threads.get(ids[0])
        if not t or t["parent"] not in known:
            continue
        want_parent = known[t["parent"]]
        if os.path.dirname(path) != want_parent and not want_parent.startswith(path + os.sep):
            dest = os.path.join(want_parent, os.path.basename(path))
            if os.path.exists(dest):
                print(hide_words(f"skip (exists): {dest}"))
                continue
            shutil.move(path, dest)
            moved += 1
            print(hide_words(f"moved: {path}\n   -> {dest}"))
    print(f"{moved} folders moved")
    sys.exit(0)

known = id_folders(root)
dupes = id_duplicates(root)
if days:
    cutoff = time.time() - float(days) * 86400
    active = {tid for tid, t in threads.items() if t["last"] >= cutoff and not t["archived"]}
    # Show each active thread under its highest ancestor, so the tree stays whole.
    tops = set()
    for tid in active:
        top = tid
        while threads[top]["parent"] in threads:
            top = threads[top]["parent"]
        tops.add(top)
    print(f"{len(active)} threads active in the last {days} days, in {len(tops)} trees\n")
    for top in sorted(tops, key=lambda x: -threads[x]["last"]):
        for tid, depth in subtree(threads, top):
            if tid in active or any(c in active for c, _ in subtree(threads, tid)):
                print(hide_words(line(tid, depth, known)))
    sys.exit(0)

if not args:
    sys.exit(__doc__)
tid = resolve(threads, args[0])
if not tid and len(title_matches(threads, args[0])) > 1:
    many = title_matches(threads, args[0])
    print(hide_words(f"{len(many)} threads match {args[0]!r}. Pass one transcript id:"))
    for c in many[:20]:
        x = threads[c]
        kind = " · scheduled run" if x["scheduled"] else ""
        gone = " · archived" if x["archived"] else ""
        print(hide_words(f"- {shown_title(root, threads, c, known)} · transcript {c} · {account_label(x['account'])}"
                         f" · active {age(x['last'])}{kind}{gone}"))
    if len(many) > 20:
        print(f"... and {len(many) - 20} more")
    sys.exit(2)
if not tid:
    sys.exit(f"No desktop session record matches {args[0]!r}. A thread started outside the desktop app has no tree; use its transcript id with handoff_extract.py.")
t = threads[tid]
if t["parent"] in threads:
    print(hide_words(f"Parent: {shown_title(root, threads, t['parent'], known)} (transcript {t['parent']})"))
elif t["parent_title"]:
    # By the parent's title only: it has no record here, so no folder or resume link to look up.
    hid = thread_tier(None, {"p": {"id": "", "local": "", "parent": None, "title": t["parent_title"]}}, "p")[0]
    print(hide_words(f"Parent: {'a private thread' if hid else t['parent_title']} (no record on this machine)"))
else:
    print("Parent: none (top-level thread)")
for sub, depth in subtree(threads, tid):
    print(hide_words(line(sub, depth, known)))
