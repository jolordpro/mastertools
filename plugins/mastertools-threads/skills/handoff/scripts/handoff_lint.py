#!/usr/bin/env python3
"""Check a written handoff, or a thread's checkpoint section, for the misses a cold reader trips on.

Usage:
  handoff_lint.py <thread folder> [--plans FILE ...] [--project DIR ...] [--since 2026-11-18T10:00Z]
  handoff_lint.py --checkpoint <PROGRESS.md> --section <thread title or words>

Thread folder checks:
  🔴 RESUME-PROMPT.md doesn't name the newest session id in .thread-id, or the newest CHANGELOG "Now" line
  🔴 "safe to re-run: yes" with no test, dry run or date on the line; 🟠 when a script it names writes files
  🟠 "final" or "approved" in a table row or list item with no quote of who said it
  🟠 no "Standing rules" block, or one with no line on how to write to the user
  🟠 a bare line number cited into a file that keeps growing (PROGRESS, CHANGELOG, ledgers): cite a heading or quote
  🟠 a term defined twice in the glossary; an id prefix (R-, D-, S-…) or path shorthand (XY/) never defined there
  --plans    🔴 ⏰ a date today or later in these plan files that the handoff never names (dates in paths and in Log
             sections don't count); ⚪ open, tabled or TBD lines to carry
  --project  🟠 files in these folders (inbox and drop folders included) newer than the last handoff and never named
Checkpoint checks, inside the thread's own part only: the heading that names it; else the lines that name it; else its
Resume here block or the `## Now` section, unless that holds Next lines for two or more threads (a shared `## Now`
is never read as this thread's):
  🔴 a line saying running, in progress or background, holding a pid or task id, with no such live process
  🟠 the same with no pid or task id to check
  🔴 more than one Next line
  🔴 a dated Next older than the newest dated line (11-20, 2026-11-20 or Nov 20 at the start of a line)
Both modes also check ~/.config/handoff/fence:
  🟠 a fence or private term under 5 characters, or found inside a word in /usr/share/dict/words: it masks ordinary
     words in every handoff (a whole word holding a term is hidden). Only the count and line numbers are printed.
Lines marked `[old]` or `[retired …]` are skipped. Exit 1 when anything is 🔴. Nothing leaves the folder it reads.
"""
import os, re, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from handoff_common import CONFIG, changelog, read_ids  # noqa: E402

args = sys.argv[1:]
if not args or "--help" in args or "-h" in args:
    print(__doc__.strip())
    sys.exit(0)


def values(name):
    if name not in args:
        return []
    i, out = args.index(name) + 1, []
    while i < len(args) and not args[i].startswith("--"):
        out.append(os.path.expanduser(args[i]))
        i += 1
    return out


def read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


def norm(t):
    return re.sub(r"\s+", " ", t).strip().lower()


SKIP = re.compile(r"\[old\]|\[retired\b", re.I)
RUNNING = re.compile(r"\b(running|in progress|background|task id|pid)\b", re.I)
PID = re.compile(r"\bpids?\s*:?\s*#?(\d{2,7})\b", re.I)
NEXT = re.compile(r"\bnext( step| action)?\b\s*(\([^)]*\))?\s*:", re.I)
DATED = re.compile(r"^\W*(?:(\d{4})-)?(\d{2})-(\d{2})\b")
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
DATED_WORDS = re.compile(r"^\W*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\b(?:,?\s+(\d{4}))?", re.I)
LABELLED_NEXT = re.compile(r"^\W*(?:\d{2}-\d{2}\s+)?([^·:\n]{2,60}?)\s*[·:]\s*next\b", re.I)
HEADING = re.compile(r"^(#+)\s+(.*)")


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def date_key(line, year):
    """(year, month, day) for a line that starts with 11-20, 2026-11-20 or Nov 20, else None."""
    m = DATED.match(line)
    try:
        if m:
            return (int(m.group(1) or year), int(m.group(2)), int(m.group(3)))
        m = DATED_WORDS.match(line)
        if m:
            return (int(m.group(3) or year), MONTHS.index(m.group(1).lower()[:3]) + 1, int(m.group(2)))
    except ValueError:
        pass
    return None


def section_at(lines, test):
    """(start, lines) of the first heading that passes test, through the next heading at its level or above."""
    for i, l in enumerate(lines):
        h = HEADING.match(l)
        if h and test(norm(h.group(2))):
            level, body = len(h.group(1)), []
            for j in range(i + 1, len(lines)):
                h2 = HEADING.match(lines[j])
                if h2 and len(h2.group(1)) <= level:
                    break
                body.append((j + 1, lines[j]))
            return i, body
    return None, []


def shared(scope):
    """True when the lines hold Next lines labelled with two or more different threads."""
    labels = {norm(m.group(1)) for _, l in scope for m in [LABELLED_NEXT.match(l)] if m}
    return len(labels) >= 2


def checkpoint(path, title):
    lines = read(path).splitlines()
    words = norm(title)
    start, scope = section_at(lines, lambda h: words in h)
    how = "its section"
    if start is None:
        named = [(i + 1, l) for i, l in enumerate(lines) if words in norm(l)]
        if named:
            how, scope = "lines naming it (no section of its own)", named
        else:
            start, scope = section_at(lines, lambda h: "resume here" in h)
            how = "its Resume here block (no section names it)"
            if start is None:
                start, scope = section_at(lines, lambda h: h == "now" or h.startswith("now "))
                how = "the ## Now section (no section names it)"
            if start is not None and shared([(n, l) for n, l in scope if not SKIP.search(l)]):
                return (f"# Checkpoint lint: {path}: no section or line names \"{title}\", and its {lines[start].strip()} "
                        f"holds several threads' lines, so none is read as this thread's: 0 red",
                        [f"⚪ nothing names \"{title}\". Give the thread its own heading or a Resume here block."])
            if start is None:
                how, scope = "nothing (no section, Resume here block or ## Now)", []
    scope = [(n, l) for n, l in scope if l.strip() and not SKIP.search(l)]
    year = time.localtime().tm_year
    out = []
    for n, l in scope:
        if RUNNING.search(l):
            pids = [int(p) for p in PID.findall(l)]
            if pids and any(alive(p) for p in pids):
                continue
            if pids or re.search(r"\btask id\b", l, re.I):
                out.append(f"🔴 line {n}: says it is running, with no live process"
                           f"{' (pid ' + ', '.join(map(str, pids)) + ' gone)' if pids else ''}. Re-check it, then rewrite it or mark it [old]: {l.strip()[:160]}")
            else:
                out.append(f"🟠 line {n}: says it is running, with no pid or task id to check. Check it live, then "
                           f"rewrite it or mark it [old]: {l.strip()[:160]}")
    nexts = [(n, l) for n, l in scope if NEXT.search(l)]
    for n, l in nexts[1:]:
        out.append(f"🔴 line {n}: a second Next line ({len(nexts)} in all). Keep one and mark the rest [old]: {l.strip()[:160]}")
    dated = [k for k in (date_key(l, year) for _, l in scope) if k]
    for n, l in nexts:
        k = date_key(l, year)
        if k and dated and k < max(dated):
            out.append(f"🔴 line {n}: this Next is dated before the newest line in the section. It may be settled: {l.strip()[:160]}")
    return f"# Checkpoint lint: {path}, {how} for \"{title}\": {sum(o.startswith('🔴') for o in out)} red", out


GROWING = re.compile(r"\b((?:PROGRESS|CHANGELOG|LEDGER|DECISIONS|RULINGS|LESSONS|INBOX|LOG)[\w.-]*\.md)\s*(?::|,?\s+line\s+|#L)(\d+)\b", re.I)
SAFE = re.compile(r"safe to re-?run\W*\s*(yes|true)\b", re.I)
SAFE_PROOF = re.compile(r"\b(tested|dry[- ]run|checked|verified)\b|\d{4}-\d\d-\d\d|\b\d{1,2}:\d\d\b", re.I)
FINAL = re.compile(r"(?<![\w/.-])(final|approved)(?![\w/-]|\.\w)", re.I)  # not inside a path or file name
QUOTE = re.compile(r"[\"“][^\"”]{3,}[\"”]")
PATH_SHORT = re.compile(r"(?<![\w/.~$<-])([A-Z]{1,3})/(?=[\w.])")
ID_USE = re.compile(r"(?<![\w/-])([A-Z]{1,4})-\d{1,4}\b")
WRITES = re.compile(r"open\([^)]*['\"][wa]b?['\"]|write_text\(|\.write\(|(?<![<>0-9&])>{1,2}\s*[\"'~/$A-Za-z]")
PLAN_DATE = re.compile(r"(?<![\w/.-])(\d{4}-\d\d-\d\d)(?![\w/-]|\.\w)")  # not inside a path or file name
LOG_HEADING = re.compile(r"^#+\s.*\b(log|changelog|history)\b", re.I)


def in_path(line, at):
    """True when position `at` sits in an absolute or home path: the text since the last quote mark or table bar
    holds ~/ or a word starting with /."""
    seg = re.split(r"[`\"'|(]", line[:at])[-1]
    return "~/" in seg or bool(re.search(r"(^|\s)/[\w.]", seg))
OPEN_LINE = re.compile(r"^\s*[-*]\s*\[ \]|\b(TBD|tabled|open question|undecided|to decide)\b|^\s*[-*]?\s*open:", re.I)


def section(text, name):
    m = re.search(rf"^#+\s*\d*\.?\s*{name}[^\n]*\n(.*?)(?=^#+\s|\Z)", text, re.S | re.M | re.I)
    return m.group(1) if m else None


def folder_lint(folder):
    out = []
    prompt = read(os.path.join(folder, "RESUME-PROMPT.md"))
    handoff = read(os.path.join(folder, "HANDOFF.md"))
    both = handoff + "\n" + prompt
    ids = read_ids(folder)
    entries = changelog(folder)
    if prompt and ids and ids[-1][:8] not in prompt:
        out.append(f"🔴 RESUME-PROMPT.md doesn't name the newest session ({ids[-1][:8]}). Rewrite it whole; never append.")
    if prompt and entries:
        m = re.search(r"^\s*[-*]?\s*\**Now\**\s*:\s*(.+)$", entries[-1][4], re.M | re.I)
        if m and norm(m.group(1)) not in norm(prompt):
            out.append(f"🔴 RESUME-PROMPT.md doesn't carry the newest CHANGELOG \"Now\": {m.group(1).strip()[:120]}")
    for name, text in (("HANDOFF.md", handoff), ("RESUME-PROMPT.md", prompt)):
        for n, l in enumerate(text.splitlines(), 1):
            if SAFE.search(l):
                if not SAFE_PROOF.search(l):
                    out.append(f"🔴 {name} line {n}: \"safe to re-run: yes\" with no test, dry run or date. Say how it was checked.")
                for script in re.findall(r"`([^`\s]+\.(?:py|sh|jsx|js))`", l):
                    src = read(os.path.expanduser(script))
                    if src and WRITES.search(src):
                        out.append(f"🟠 {name} line {n}: {script} writes files; say what a second run overwrites.")
            if (l.lstrip().startswith(("|", "-", "*")) and FINAL.search(l) and not QUOTE.search(l)
                    and not re.search(r"\bnot (yet )?(final|approved)\b", l, re.I)):
                out.append(f"🟠 {name} line {n}: \"{FINAL.search(l).group(1)}\" with no quote of who said so: {l.strip()[:120]}")
            for g in GROWING.finditer(l):
                out.append(f"🟠 {name} line {n}: {g.group(1)} line {g.group(2)} will move as the file grows. Cite a heading or quote the line.")
    rules = section(both, r"Standing rules")
    if rules is None:
        out.append("🟠 no \"Standing rules\" block. Copy the rules the next thread must follow, including how to write to the user.")
    elif not re.search(r"\b(write|writing|words|lines|tone|plain|poll|ask)\b", rules, re.I):
        out.append("🟠 the Standing rules block has no line on how to write to the user.")
    gloss = section(handoff, r"Glossary") or ""
    terms = [norm(m.group(1)) for m in re.finditer(r"^\s*[-*|]\s*\**`?([^:*`|]{1,40}?)`?\**\s*[:|—-]", gloss, re.M)]
    for t in sorted({t for t in terms if terms.count(t) > 1}):
        out.append(f"🟠 glossary defines \"{t}\" more than once. One meaning per term.")
    shorts = {m.group(1) for l in both.splitlines() for m in PATH_SHORT.finditer(l) if not in_path(l, m.start())}
    for p in sorted(shorts):
        if not re.search(rf"(?<![\w/]){p}/", gloss):
            out.append(f"🟠 the path shorthand {p}/ is used but never defined in the glossary.")
    used = sorted({m.group(1) for m in ID_USE.finditer(both)})
    for p in used:
        if not re.search(rf"(?<![\w-]){p}-", gloss) and not re.search(rf"\b{p}\b\s*[-:=]", gloss):
            out.append(f"🟠 ids like {p}-n are used but never defined in the glossary.")
    today = time.strftime("%Y-%m-%d")
    for plan in values("--plans"):
        log = False
        for n, l in enumerate(read(plan).splitlines(), 1):
            if HEADING.match(l):
                log = bool(LOG_HEADING.match(l))
            if log:
                continue  # a log records the past; its dates are no deadlines
            for d in PLAN_DATE.findall(l):
                if d >= today and d not in both:  # a deadline due today is still ahead of the next session
                    out.append(f"🔴 ⏰ {plan} line {n}: {d} is {'today' if d == today else 'ahead'} and the handoff never names it: {l.strip()[:120]}")
            if OPEN_LINE.search(l):
                out.append(f"⚪ open in {os.path.basename(plan)} line {n}: {l.strip()[:120]}. Carry it or say why not.")
    since = None
    if "--since" in args:
        try:
            since = time.mktime(time.strptime(args[args.index("--since") + 1].rstrip("Z")[:16], "%Y-%m-%dT%H:%M")) - time.timezone
        except (ValueError, IndexError):
            sys.exit("--since needs a UTC time like 2026-11-18T10:00Z")
    last = since or max([os.path.getmtime(os.path.join(folder, n)) for n in ("HANDOFF.md", "CHANGELOG.md")
                         if os.path.isfile(os.path.join(folder, n))] or [0])
    for proj in values("--project"):
        base = proj.rstrip(os.sep).count(os.sep)
        for d, dirs, files in os.walk(proj):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x not in ("node_modules", "__pycache__")]
            if d.count(os.sep) - base >= 3:
                dirs[:] = []
            for f in files:
                fp = os.path.join(d, f)
                if f.startswith(".") or os.path.getmtime(fp) <= last or f in both:
                    continue
                kind = " (inbox or drop folder)" if re.search(r"(^|/)_?(inbox|drops?)(/|$)", os.path.relpath(d, proj), re.I) else ""
                out.append(f"🟠 {fp}{kind} changed after the last handoff and isn't named in it.")
    return f"# Handoff lint: {folder}: {sum(o.startswith('🔴') for o in out)} red", out


def fence_lint(path=os.path.join(CONFIG, "fence"), words="/usr/share/dict/words"):
    """Fence terms that mask ordinary words. Masking stays fail-closed, so a short or
    common term hides every word around it; this warns. The term itself is never printed."""
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return []
    try:
        common = [w.strip().lower() for w in open(words, encoding="utf-8", errors="replace") if w.strip()]
    except OSError:
        common = []
    bad = []
    for n, l in enumerate(lines, 1):
        l = l.strip()
        if not l or l.startswith("#") or l.lower().startswith("handoff_path:"):
            continue
        term = (l.split(":", 1)[1] if l.lower().startswith("private:") else l).strip().lower()
        if term and (len(term) < 5 or any(term in w and term != w for w in common)):
            bad.append(n)
    if not bad:
        return []
    return [f"🟠 {len(bad)} fence term{'s' if len(bad) > 1 else ''} in ~/.config/handoff/fence (line{'s' if len(bad) > 1 else ''} "
            f"{', '.join(map(str, bad))}) {'are' if len(bad) > 1 else 'is'} under 5 characters or sit{'' if len(bad) > 1 else 's'} "
            f"inside a common word, so every word holding {'them' if len(bad) > 1 else 'it'} is hidden in handoffs. "
            f"Use a distinctive term of 5 or more characters."]


if "--checkpoint" in args:
    cp, title = (values("--checkpoint") or [None])[0], " ".join(values("--section"))
    if not cp or not title:
        sys.exit("--checkpoint needs a file and --section needs the thread's title or words from it")
    head, lines = checkpoint(cp, title)
else:
    head, lines = folder_lint(os.path.expanduser(args[0]))
lines = lines + fence_lint()
print(head + "\n\n" + ("\n".join(lines) if lines else "🟢 Nothing found."))
sys.exit(1 if any(l.startswith("🔴") for l in lines) else 0)
