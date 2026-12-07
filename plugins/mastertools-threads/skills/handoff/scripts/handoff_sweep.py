#!/usr/bin/env python3
"""Daily backup sweep: back up every live thread that has no fresh auto-backup.

The auto-backup runs from the Stop hook, and a turn that is cut short (stopped, interrupted) never fires it.
A thread whose only turn ended on an interrupt would otherwise never be backed up.
This sweep finds threads whose transcript changed after their last backup and runs handoff_auto.py on each,
so the same opt-in, size floor, fence and private rules apply as on every auto-backup. Uses no plan usage.

A thread counts when it is unarchived, active in the last --days days (default 30,
the same window handoff-resume offers), idle for --idle minutes (default 30, so a turn still running is
left to its own Stop hook), at least 150 KB, and its stamp is missing or older than its last message. The stamp is
written only after a backup succeeded, and its time is the last line that backup covered, so any
later line is a turn no backup has seen and a 2-second slack is enough; the old 10 minutes, then 60 seconds, dropped
a last turn that came soon after a backup or while one ran. A thread with a stale stamp runs with --force, so the auto-backup's
30-minute throttle never turns a needed backup into a silent skip counted as failed. A thread whose backup
times out counts as not backed up and the sweep goes on to the next.
Activity is the last timestamped line, not the file's change time. Prints counts and 8-character ids only, never titles.

Run:  handoff_sweep.py [--dry-run] [--days N] [--idle MIN]
"""
import argparse, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from handoff_common import CONFIG, find_transcript, load_threads  # noqa: E402
from handoff_auto import MIN_BYTES, STAMPS, last_activity  # noqa: E402
from handoff_account import LIVE_DAYS  # noqa: E402

# A stamp carries the time of the last line its backup covered, so any later line means a turn
# no backup has seen yet: the Stop hook skipped it (throttle, or a backup still running) and the sweep must catch it.
# The slack only absorbs clock rounding.
SLACK = 2
PER_THREAD = 600  # seconds one thread's backup may take
def stale(threads, days, idle, now=None):
    now = now or time.time()
    out = []
    for tid, t in threads.items():
        if t.get("archived"):
            continue
        tr = find_transcript(tid)
        if not tr:
            continue
        try:
            size = os.path.getsize(tr)
        except OSError:
            continue
        m = last_activity(tr)
        if size < MIN_BYTES or now - m > days * 86400 or now - m < idle * 60:
            continue
        st = os.path.join(STAMPS, tid)
        if os.path.exists(st) and os.path.getmtime(st) + SLACK >= m:
            continue
        out.append(tid)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--days", type=float, default=LIVE_DAYS)
    ap.add_argument("--idle", type=float, default=30)
    a = ap.parse_args()
    if not os.path.exists(os.path.join(CONFIG, "auto")):
        return
    threads = load_threads()
    todo = stale(threads, a.days, a.idle)
    done, failed = [], []
    for tid in todo:
        if a.dry_run:
            continue
        st = os.path.join(STAMPS, tid)
        before = os.path.getmtime(st) if os.path.exists(st) else 0
        # A stamp older than the thread's last activity (every stamped thread on this list) would hit the throttle.
        cmd = [sys.executable, "-I", os.path.join(HERE, "handoff_auto.py"), tid] + (["--force"] if before else [])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=PER_THREAD)
        except subprocess.TimeoutExpired:
            failed.append(tid)
            continue
        (done if r.returncode == 0 and os.path.exists(st) and os.path.getmtime(st) > before else failed).append(tid)
    print("sweep %s: %d live threads, %d with no fresh backup%s" % (
        time.strftime("%Y-%m-%d %H:%M"), sum(1 for t in threads.values() if not t.get("archived")), len(todo),
        "" if a.dry_run else ", %d backed up, %d not" % (len(done), len(failed))))
    for tid in todo:
        print("  %s %s" % (tid[:8], "listed" if a.dry_run else ("backed up" if tid in done else "NOT backed up")))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
