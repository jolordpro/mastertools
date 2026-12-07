#!/usr/bin/env python3
"""Distill a Claude Code transcript (.jsonl) into a handoff digest.

Usage: handoff_extract.py <transcript.jsonl | cli-session-id> [--summaries N] [--since 2026-10-28T19:40Z] [--out FILE]
                           [--user-only | --pending]

--user-only prints only the user's own messages, verbatim, with transcript line numbers (for a large transcript).
--pending prints only the "Pending Tasks" and "Open for ..." blocks of the compaction summaries, newest first.

--since keeps only what happened after that time (UTC), for a handoff update. handoff_tree.py prints the value.

Prints, in order:
  1. Stats (size, dates, compactions)
  2. Every message the thread received, tagged [USER] or by the session that sent it
     (system notes and tool output removed)
  3. The newest N compaction summaries in full (default 2); older ones listed by date and size
  4. Done criteria as stated, verbatim; questions put to the user and whether each was answered
  5. Files written or edited, shared docs written through connectors (with the version read and the one written),
     artifacts published, sessions started, git commits
Every message carries its transcript line number, so a handoff can cite "line N" and the next thread can check it.
"""
import json, re, sys, glob, os, argparse
from collections import OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handoff_common import redact  # noqa: E402

INJECTED = re.compile(r"<(system-reminder|task-notification|side-sessions-event|local-command-stdout|"
                      r"local-command-caveat|command-name|command-message|command-args|ci-monitor-event)"
                      r"[^>]*>.*?</\1>", re.S)
SKIP_PREFIXES = ("Base directory for this skill", "[Image:",
                 "This session is being continued", "Caveat:")


CHILD_NOTE = re.compile(r'The session "([^"]+)" you started \(local_[^)]*\) finished a turn\. It reported[^:]*:\s*"(.{0,600}?)"(?:\s|$|\.)', re.S)
SHELL_WRITE = re.compile(r"(^|[;&|]\s*)(patch|cp|mv|rsync|ditto|tee|mkdir|unzip|zip|ln|touch|python3?|node|bash|sh|\./\S+)\s|open\([^)]*['\"][wa]b?['\"]|write_text\(|sed\s+-i|(?<![<>0-9&])>{1,2}\s*[\"'~/A-Za-z$]")


GIT_COMMIT = re.compile(r"(^|[;&|(]\s*|\n\s*)git(\s+-C\s+(\"[^\"]*\"|'[^']*'|\S+))?\s+commit\b")
# Files a shell command creates: `> file`, `>> file` (heredocs included, once their bodies are stripped) and `tee file`.
REDIRECT = re.compile(r"(?<![<>0-9&=-])>{1,2}\s*(\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&|<>()\"']+))")
TEE = re.compile(r"\btee\s+(?:-a\s+)?(\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&|<>()\"']+))")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)\n\s*\2\b", re.S)


def recent_files(folder, since, depth=3, limit=4000):
    """Files under folder (a few levels deep) modified after `since`, newest first, as paths relative to folder."""
    out, seen = [], 0
    if not os.path.isdir(folder):
        return out
    base = folder.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, files in os.walk(folder):
        dirnames[:] = [x for x in dirnames if not x.startswith(".") and x not in ("node_modules", "__pycache__")]
        if dirpath.count(os.sep) - base >= depth:
            dirnames[:] = []
        for f in files:
            seen += 1
            if seen > limit:
                return [x for _, x in sorted(out, reverse=True)]
            fp = os.path.join(dirpath, f)
            try:
                mt = os.path.getmtime(fp)
            except OSError:
                continue
            if mt > since:
                out.append((mt, os.path.relpath(fp, folder)))
    return [x for _, x in sorted(out, reverse=True)]


def strip_heredocs(cmd):
    """Return the command with heredoc bodies removed, plus the bodies, so text inside a heredoc isn't read as shell."""
    bodies = [m.group(3) for m in HEREDOC.finditer(cmd)]
    return HEREDOC.sub("<<HEREDOC", cmd), bodies


TEMP = ("/private/tmp", "/tmp", "/var/folders", "$S", "$P", "$B")


DONE = re.compile(r"^[ \t>*#_-]*(Done looks like|Definition of done|Done when|Done means)\b.*?(?=\n[ \t]*\n(?![ \t]*[-*\d])|\Z)",
                  re.I | re.S | re.M)


def find_transcript(arg):
    if os.path.exists(arg):
        return arg
    hits = glob.glob(os.path.expanduser(f"~/.claude/projects/*/{arg}.jsonl"))
    if not hits:
        sys.exit(f"No transcript found for {arg}")
    return hits[0]


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return ""


def is_tool_result(content):
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("--summaries", type=int, default=2)
    ap.add_argument("--out")
    ap.add_argument("--since", help="UTC time, e.g. 2026-10-28T19:40Z: keep only what happened after it")
    ap.add_argument("--user-only", action="store_true", help="only the user's messages, with line numbers")
    ap.add_argument("--pending", action="store_true", help="only the pending and open blocks of compaction summaries")
    a = ap.parse_args()
    since = a.since.rstrip("Z") if a.since else None
    path = find_transcript(a.transcript)

    inbox, summaries, written, artifacts, sessions, commits, shell_writes, denials = [], [], OrderedDict(), OrderedDict(), [], [], [], []
    seen = set()
    pending_sessions = {}  # tool_use id -> index in sessions
    shell_files = OrderedDict()  # path -> last ts
    shell_made = set()  # files a redirect or tee wrote, listed with the written files
    first = last = None
    questions, pending_q, docs, pending_docs = [], {}, [], {}  # docs: (ts, tool, doc id, base version, new version)
    for lineno, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        uid = r.get("uuid")
        if uid:
            if uid in seen:  # compaction re-emits kept messages with the same uuid
                continue
            seen.add(uid)
        ts = r.get("timestamp")
        if since and ts and ts[:len(since)] < since:
            continue
        if ts:
            first = first or ts
            last = ts
        msg = r.get("message") or {}
        content = msg.get("content")
        if r.get("isCompactSummary"):
            summaries.append((ts, text_of(content), lineno))
            continue
        if r.get("type") == "user" and is_tool_result(content):
            for b in content:
                t = b.get("content") if isinstance(b, dict) else None
                t = t if isinstance(t, str) else text_of(t)
                tid = b.get("tool_use_id") if isinstance(b, dict) else None
                if tid in pending_q:
                    for i in pending_q.pop(tid):  # one poll can hold several questions under one tool id
                        q = questions[i]
                        questions[i] = q[:3] + (("NOT answered (refused or dismissed)" if b.get("is_error") else
                                                 "answered: " + re.sub(r"\s+", " ", t or "")[:300]),)
                if tid in pending_docs:
                    i = pending_docs.pop(tid)
                    m = re.search(r"\b(?:version|rev(?:ision)?)[\"':=\s]+([\w.:-]{1,40})", t or "", re.I)
                    docs[i] = docs[i][:4] + ("REFUSED" if b.get("is_error") else (m.group(1) if m else "not in the reply"),)
                if tid in pending_sessions and b.get("is_error"):
                    i = pending_sessions.pop(tid)
                    sessions[i] = (sessions[i][0], sessions[i][1], "this start was REFUSED; it may have started later another way")
                if b.get("is_error") and re.search(r"denied|not allowed|permission", t or "", re.I):
                    denials.append((ts, (t or "")[:200].replace("\n", " ")))
        peer = (r.get("origin") or {}).get("kind") == "peer"
        if r.get("type") == "user" and not is_tool_result(content) and (peer or not r.get("isMeta")):
            raw = text_of(content)
            for name, said in CHILD_NOTE.findall(raw):  # reports from sessions this thread started arrive inside system notes
                inbox.append((ts, f"[FROM SESSION '{name}' (not the user)] reported: {said}", lineno))
            t = INJECTED.sub("", raw).strip()
            if t and not t.startswith(SKIP_PREFIXES):
                m = re.search(r'<cross-session-message[^>]*name="([^"]*)"', t)
                if m:
                    who = f"FROM SESSION '{m.group(1)}' (not the user)"
                elif not inbox and t.startswith("Background (from the session"):
                    who = "BRIEF FROM PARENT SESSION (not the user)"
                else:
                    who = "USER"
                inbox.append((ts, f"[{who}] {t}", lineno))
        if r.get("type") == "assistant" and isinstance(content, list):
            for b in content:
                if not isinstance(b, dict) or b.get("type") != "tool_use":
                    continue
                name, inp = b.get("name", ""), b.get("input") or {}
                if name == "AskUserQuestion" or name.endswith("wrap_up") and inp.get("ask"):
                    qs = [q.get("question", "") for q in inp.get("questions", []) if isinstance(q, dict)] or [inp.get("ask", "")]
                    for q in qs:
                        pending_q.setdefault(b.get("id"), []).append(len(questions))
                        questions.append((ts, lineno, q, "no reply in the transcript"))
                    if name.endswith("wrap_up"):
                        questions[-1] = questions[-1][:3] + ("asked at the end of a turn: look for the user's next message",)
                        pending_q.pop(b.get("id"), None)
                elif name.startswith("mcp__") and isinstance(inp.get("container"), dict) and inp["container"].get("id") \
                        and not re.search(r"__(read|get|query|list|search|fetch|export|guide)\w*$", name):
                    pending_docs[b.get("id")] = len(docs)
                    docs.append((ts, name, inp["container"]["id"], inp["container"].get("version") or "not given", "no reply"))
                elif name in ("Write", "Edit", "NotebookEdit") and inp.get("file_path"):
                    written[os.path.normpath(inp["file_path"])] = ts
                elif name == "Artifact" and inp.get("action", "publish") == "publish" and not inp.get("asset"):
                    key = inp.get("url") or inp.get("file_path") or inp.get("type_url")
                    if key:
                        artifacts[key] = ts
                elif name.endswith("start_session"):
                    pending_sessions[b.get("id")] = len(sessions)
                    sessions.append((ts, inp.get("title", "") or inp.get("proposal_id", ""), inp.get("initiation", "")))
                elif name == "Bash":
                    cmd = inp.get("command", "")
                    shell, bodies = strip_heredocs(cmd)
                    if GIT_COMMIT.search(shell):
                        m = re.search(r'-m\s+["\'](.{0,120})', shell)
                        if m:
                            msg = m.group(1)
                        elif re.search(r"-F\s+-", shell) and bodies:
                            msg = bodies[0].strip().splitlines()[0][:120] if bodies[0].strip() else "(empty message)"
                        else:
                            msg = "(message from a file or editor)"
                        commits.append((ts, msg))
                    elif SHELL_WRITE.search(cmd) or "<<" in cmd:
                        m = re.search(r'cd\s+("([^"]+)"|\'([^\']+)\'|(\S+))', shell)
                        d = (m.group(2) or m.group(3) or m.group(4)).rstrip(";&") if m else None
                        if d and "$" in d:
                            d = None  # a shell variable, not a real folder
                        for rm in list(REDIRECT.finditer(shell)) + list(TEE.finditer(shell)):
                            target = os.path.expanduser(rm.group(2) or rm.group(3) or rm.group(4) or "")
                            if not target or "$" in target or target.startswith(("/dev/", "&")):
                                continue
                            if not target.startswith("/") and not re.search(r"\.[A-Za-z0-9]{1,6}$", target):
                                continue  # a bare word after > is more often code than a file
                            full = target if target.startswith("/") else (os.path.join(d, target) if d else None)
                            if full and not full.startswith(TEMP):
                                full = os.path.normpath(full)
                                written[full] = ts
                                shell_made.add(full)
                        if d and not d.startswith(TEMP):
                            shell_writes.append((ts, d))
                        found = re.findall(r'["\']([^"\'\n]{1,200}\.[A-Za-z0-9]{1,6})["\']', cmd) + re.findall(r'()>>?\s*([^\s;&|"\']+\.[A-Za-z0-9]{1,6})(?=[\s;&|)]|$)|()>>?\s*([~/][^\s;&|"\'$]+)', shell)
                        for lit in found:
                            lit = lit if isinstance(lit, str) else next((x for x in lit if x), "")
                            if "$" in lit or lit.startswith("/dev/"):
                                continue
                            lit = os.path.expanduser(lit)
                            full = lit if lit.startswith("/") else (os.path.join(d, lit) if d else None)
                            if full and not full.startswith(TEMP):
                                full = os.path.normpath(full)
                                if full in shell_made:
                                    continue
                                if full in written:
                                    written[full] = ts  # later shell edit of a file also edited with Edit/Write
                                else:
                                    shell_files[full] = ts

    out = []
    p = out.append
    if a.user_only or a.pending:
        if a.user_only:
            p(f"# The user's messages, verbatim, with transcript line numbers\n\n- File: {path}\n")
            for ts, t, n in inbox:
                if t.startswith("[USER]"):
                    p(f"**line {n} · {ts}**\n{t[len('[USER] '):]}\n")
        else:
            p(f"# Pending and open blocks from the compaction summaries, newest first\n\n- File: {path}\n")
            block = re.compile(r"^(?:#+\s*|\d+\.\s*|\*\*)?(Pending Tasks?|Open for [^:\n]*|Still open[^:\n]*)[*:]*.*?(?=^(?:#+\s|\d+\.\s+\*{0,2}(?:Primary Request|Key Technical|Files and Code|Errors|Problem Solving|All user messages|"
                               r"Pending Tasks?|Current Work|Optional Next Step|Open for|Still open)\b)|\Z)",
                               re.S | re.M | re.I)
            for ts, t, n in reversed(summaries):
                for m in block.finditer(t):
                    p(f"### Summary at {ts} (line {n})\n\n{m.group(0).strip()}\n")
        text = redact("\n".join(out))
        if a.out:
            open(a.out, "w").write(text)
            print(f"Wrote {a.out} ({len(text)} chars)")
        else:
            print(text)
        return
    p(f"# Transcript digest\n\n- File: {path}\n- Size: {os.path.getsize(path)/1e6:.1f} MB\n"
      f"- From {first} to {last}" + (f" (only what came after {a.since})" if since else "") + f"\n- Compactions: {len(summaries)}\n"
      f"- Messages in: {len(inbox)} ({sum(1 for _, t, _ in inbox if t.startswith('[USER]'))} from the user, the rest from other sessions)\n")
    p("## Messages in (verbatim; long ones trimmed to 1500 chars). Only [USER] lines are the user's words.\n")
    for ts, t, n in inbox:
        p(f"**{ts} · line {n}**\n{t[:1500]}{' …[trimmed]' if len(t) > 1500 else ''}\n")
    p(f"## Compaction summaries\n")
    older = summaries[:-a.summaries] if a.summaries else summaries
    for ts, t, n in older:
        p(f"- {ts} (line {n}): {len(t)} chars (not shown; rerun with --summaries {len(summaries)} or grep the transcript)")
    for ts, t, n in summaries[-a.summaries:] if a.summaries else []:
        p(f"\n### Summary at {ts} (line {n})\n\n{t}\n")
    p("## Done criteria as stated (verbatim; quote these, never paraphrase)\n")
    for ts, t, n in inbox:
        for m in DONE.finditer(t):
            p(f"- line {n} · {t[1:t.index(']')]}:\n{m.group(0).strip()}\n")
    p("## Questions put to the user\n")
    for ts, n, q, status in questions:
        p(f"- line {n} · {ts[:16] if ts else ''} · {q[:300]} · {status}")
    p("")
    p("## Files written or edited (last touch)\n")
    for f, ts in written.items():
        flag = "" if os.path.exists(f) else "  (MISSING now)"
        if f.startswith(("/private/tmp", "/tmp", "/var/folders")):
            flag += "  (TEMP: copy into the project before handoff)"
        if f in shell_made:
            flag += "  (shell)"
        p(f"- {ts[:16] if ts else ''} {f}{flag}")
    p("\n## Shared docs written through connectors (re-read each before writing again: others may have changed it)\n")
    for ts, tool, doc, base, new in docs:
        p(f"- {ts[:16] if ts else ''} {doc} via {tool} · version read: {base} · version written: {new}")
    p("\n## Artifacts published (account-bound)\n")
    for k, ts in artifacts.items():
        flag = "  (TEMP source: copy into the project)" if k.startswith(("/private/tmp", "/tmp")) else ""
        p(f"- {ts[:16] if ts else ''} {k}{flag}")
    p("\n## Sessions started\n")
    for ts, title, init in sessions:
        p(f"- {ts[:16] if ts else ''} {title} ({init})")
    start = first and __import__("datetime").datetime.fromisoformat(first.replace("Z", "+00:00")).timestamp()
    p("\n## Folders where shell commands or scripts ran, with files changed since this thread started. The list above misses these\n")
    folders = OrderedDict()
    for ts, d in shell_writes:
        n, _ = folders.get(d, (0, ts))
        folders[d] = (n + 1, ts)
    for d, (n, ts) in folders.items():
        changed = recent_files(os.path.expanduser(d), start) if start else []
        if changed:
            more = f" (+{len(changed) - 8} more)" if len(changed) > 8 else ""
            p(f"- last {ts[:16] if ts else ''} · {n} commands · {d}\n  changed: " + ", ".join(changed[:8]) + more)
    p("\n## Files named in those shell commands and changed on disk since this thread started\n")
    for f, ts in shell_files.items():
        try:
            if os.path.isfile(f) and (not start or os.path.getmtime(f) >= start):
                p(f"- {ts[:16] if ts else ''} {f}")
        except OSError:
            pass
    p("\n## Permission denials and refused actions\n")
    for ts, t in denials:
        p(f"- {ts[:16] if ts else ''} {t}")
    p("\n## Git commits\n")
    for ts, m in commits:
        p(f"- {ts[:16] if ts else ''} {m}")
    text = redact("\n".join(out))
    if a.out:
        open(a.out, "w").write(text)
        print(f"Wrote {a.out} ({len(text)} chars, ~{len(text)//4} tokens)")
    else:
        print(text)


if __name__ == "__main__":
    main()
