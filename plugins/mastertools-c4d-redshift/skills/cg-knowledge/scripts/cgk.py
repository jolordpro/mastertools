#!/usr/bin/env python3
"""cgk.py: front door to the CG knowledge base. Stdlib only. Run with python3 -I.

  cgk.py where                     where the knowledge base is, and its card counts
  cgk.py find <words...> [--all]   search (hands off to the base's own kb.py)
  cgk.py show <card-id...>         print whole cards
  cgk.py grade <card-id...>        evidence grade per card: EVIDENCE, TO-VERIFY or MISSING
  cgk.py grade --strict <ids...>   same, exit 1 unless every card is EVIDENCE
  cgk.py feeds                     the names cards list in `feeds:` (skills, checks, plan steps), with counts
  cgk.py feeds <name> [--all]      cards that feed that skill or check, by domain, with status·confidence

The location comes from $CG_KNOWLEDGE_DIR, else the first line of
~/.config/cg-knowledge/dir, else the cards bundled with this plugin at
${CLAUDE_PLUGIN_ROOT}/knowledge/. The path is never kept in this skill.
Exit 3 means the knowledge base is not reachable on this machine.

Overlays: each further line of ~/.config/cg-knowledge/dir names an extra card
folder (one that holds its own cards/<topic>/*.md), searched on top of the base.
$CG_KNOWLEDGE_OVERLAYS (folders separated by ':') replaces those lines. When
$CG_KNOWLEDGE_DIR is set the dir file is not read at all. On a clash of card ids
the base wins, then the earlier overlay; a repeated id inside one folder keeps
both cards, as the base does. Overlay paths must be absolute (or start with ~/);
a relative, missing or repeated folder is skipped with a warning on stderr. Two
overlays with the same folder name are told apart as parent/name. An overlay card
that can't be read as UTF-8 is skipped with a warning. With no overlays, every
command runs as before.
"""
import datetime
import os
import pathlib
import re
import subprocess
import sys

CONFIG = pathlib.Path.home() / ".config" / "cg-knowledge" / "dir"
NOT_REACHABLE = 3


def bundled():
    """The plugin's bundled knowledge folder: ${CLAUDE_PLUGIN_ROOT}/knowledge/.
    When the variable isn't set, the plugin root is found from this file
    (<plugin>/skills/cg-knowledge/scripts/cgk.py)."""
    plugin = os.environ.get("CLAUDE_PLUGIN_ROOT", "").strip()
    base = pathlib.Path(plugin).expanduser() if plugin else pathlib.Path(__file__).resolve().parents[3]
    return base / "knowledge"


def config_lines():
    """The dir file's lines, or [] when $CG_KNOWLEDGE_DIR is set or the file is absent."""
    if os.environ.get("CG_KNOWLEDGE_DIR", "").strip() or not CONFIG.is_file():
        return []
    return CONFIG.read_text(encoding="utf-8").splitlines()


def locate():
    raw = os.environ.get("CG_KNOWLEDGE_DIR", "").strip()
    source = "$CG_KNOWLEDGE_DIR"
    if not raw and CONFIG.is_file():
        lines = config_lines()
        raw, source = (lines[0].strip() if lines else ""), str(CONFIG)
    if not raw:
        root = bundled()
        if (root / "scripts" / "kb.py").is_file() and (root / "cards").is_dir():
            return root, "the plugin's bundled knowledge"
        return None, f"not set: no $CG_KNOWLEDGE_DIR, no ~/.config/cg-knowledge/dir, and no bundled cards at {root}"
    root = pathlib.Path(raw).expanduser()
    if not (root / "scripts" / "kb.py").is_file() or not (root / "cards").is_dir():
        return None, f"{source} points at {root}, which has no scripts/kb.py and cards/"
    return root, source


def overlay_list(root):
    """Overlay folders as (name, path), in order. Relative, missing or duplicate folders
    warn on stderr and are left out. Names are unique: a folder name already in use
    becomes parent/name, then parent/name-N."""
    env = os.environ.get("CG_KNOWLEDGE_OVERLAYS", "").strip()
    raw = env.split(":") if env else config_lines()[1:]
    seen = {root.resolve()}
    names = set()
    out = []
    for line in raw:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        path = pathlib.Path(line).expanduser()
        if not path.is_absolute():
            print(f"cgk: overlay folder {line} is not an absolute path (use /... or ~/...); skipped", file=sys.stderr)
            continue
        if not (path / "cards").is_dir():
            print(f"cgk: overlay folder {path} has no cards/ folder; skipped, the base is still searched", file=sys.stderr)
            continue
        if path.resolve() in seen:
            print(f"cgk: overlay folder {path} is listed twice or is the base; skipped", file=sys.stderr)
            continue
        seen.add(path.resolve())
        name = path.name
        if name in names:
            name = f"{path.parent.name}/{path.name}"
            n = 2
            while name in names:
                name, n = f"{path.parent.name}/{path.name}-{n}", n + 1
        names.add(name)
        out.append((name, path))
    return out


_warned = set()


def read_card(p):
    """parse(p), or None after one stderr warning when the file can't be read as UTF-8 text."""
    try:
        return parse(p)
    except (UnicodeDecodeError, OSError) as e:
        if p not in _warned:
            _warned.add(p)
            print(f"cgk: skipped unreadable card {p} ({type(e).__name__})", file=sys.stderr)
        return None


def all_cards(root, overlays):
    """Every card as (folder name or None for the base, folder root, path), base first.
    A card whose id belongs to an earlier folder is left out and reported as a clash;
    a repeated id inside one folder keeps both cards. Unreadable cards are skipped
    with a warning. Returns (cards, clashes)."""
    rows, clashes, owner = [], [], {}
    for name, base in [(None, root)] + overlays:
        for p in sorted((base / "cards").rglob("*.md")):
            card = read_card(p)
            if card is None:
                continue
            cid = card[0].get("id") or p.stem
            if cid in owner and owner[cid] != name:
                clashes.append((cid, name, owner[cid]))
                continue
            owner.setdefault(cid, name)
            rows.append((name, base, p))
    return rows, clashes


def tag(name):
    return f" [{name}]" if name else ""


def find_merged(root, overlays, words, show_all):
    """kb.py's ranking run over the base and every overlay; overlay hits carry their folder name."""
    words = [w.lower() for arg in words for w in arg.split()]
    scored = []
    for name, base, p in all_cards(root, overlays)[0]:
        meta, body = parse(p)
        head = (meta.get("title", "") + " " + meta.get("tags", "") + " " + meta.get("id", "")).lower()
        rest = body.lower()
        hits = sum(3 * head.count(w) + rest.count(w) for w in words)
        matched = sum(1 for w in words if w in head or w in rest)
        if matched:
            scored.append((matched, hits, name, base, p, meta, body))
    scored.sort(key=lambda s: (-s[0], -s[1]))
    if not scored:
        print("Nothing in the knowledge base for: " + " ".join(words))
        return 1
    for matched, hits, name, base, p, meta, body in scored[: None if show_all else 8]:
        print(f"{meta.get('id', p.stem)} · {meta.get('status', '?')} · {meta.get('confidence', '?')} · recheck {meta.get('recheck_by', '?')}{tag(name)}")
        print(f"  {meta.get('title', '')}")
        first = next((l for l in body.splitlines() if l.strip()), "")
        print(f"  {first[:160]}")
        print(f"  {p.relative_to(base)}  ({matched}/{len(words)} words)")
    return 0


def parse(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if not m:
        return {}, text
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2)


def card_path(root, cid, overlays=()):
    """(path, folder name or None, folder root), base first, then overlays in order; (None, None, None) if absent."""
    # ids are lowercase words and hyphens; anything else (a pasted list, a glob) is not a card
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", cid):
        return None, None, None
    for name, base in [(None, root)] + list(overlays):
        hits = sorted((base / "cards").glob(f"*/{cid}.md"))
        if hits:
            return hits[0], name, base
    return None, None, None


def grade(meta, today):
    """EVIDENCE only for a full read (V) at medium or high confidence, in date, with no open conflict."""
    why = []
    if meta.get("status") != "V":
        why.append(f"status {meta.get('status', '?')} (summary or inference, not a full read)")
    if meta.get("confidence") not in ("medium", "high"):
        why.append(f"confidence {meta.get('confidence', '?')}")
    due = meta.get("recheck_by", "")
    if due and due < today:
        why.append(f"past recheck_by {due}")
    conflict = meta.get("conflicts", "none")
    if not conflict.startswith("none"):
        why.append(f"conflicts: {conflict}")
    return ("EVIDENCE", "") if not why else ("TO-VERIFY", "; ".join(why))


def feed_key(name):
    """'polish coach', 'Polish-Coach' and 'polish_coach' are one name."""
    return re.sub(r"[\s_-]+", "-", name.strip().strip("'\"").lower())


def feeds_of(meta):
    raw = meta.get("feeds", "").strip().strip("[]")
    return {feed_key(x) for x in raw.split(",") if x.strip()}


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 2
    root, source = locate()
    if root is None:
        print(f"Knowledge base not reachable on this machine ({source}).")
        print("Carry on without it, and say so once. Don't search the disk for it.")
        return NOT_REACHABLE
    cmd, rest = argv[0], argv[1:]
    overlays = overlay_list(root)

    if cmd == "where":
        def count(base):
            counts = {}
            for p in (base / "cards").rglob("*.md"):
                card = read_card(p)
                if card is None:
                    continue
                st = card[0].get("status", "?")
                counts[st] = counts.get(st, 0) + 1
            return f"{sum(counts.values())} cards: " + ", ".join(f"{counts[k]} {k}" for k in sorted(counts))
        print(f"{root}  (from {source})")
        print(count(root))
        for name, base in overlays:
            print(f"overlay [{name}] {base}")
            print("  " + count(base))
        for cid, name, owner in all_cards(root, overlays)[1] if overlays else []:
            print(f"id clash: {cid} is in [{name}] and in {'the base' if owner is None else '[' + owner + ']'}; "
                  f"{'the base' if owner is None else '[' + owner + ']'} wins")
        return 0

    if cmd == "find" and rest:
        if overlays:
            return find_merged(root, overlays, [w for w in rest if w != "--all"], "--all" in rest)
        return subprocess.call([sys.executable, "-I", str(root / "scripts" / "kb.py"), "find", *rest])

    if cmd == "show" and rest:
        missing = 0
        for cid in rest:
            p, name, base = card_path(root, cid, overlays)
            if p is None:
                print(f"{cid}: no such card")
                missing += 1
                continue
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError) as e:
                print(f"{cid}: unreadable card {p} ({type(e).__name__})")
                missing += 1
                continue
            print(f"==={tag(name)} {p.relative_to(base)}")
            print(text.rstrip())
            print()
        return 1 if missing else 0

    if cmd == "grade":
        strict = "--strict" in rest
        ids = [w for w in rest if w != "--strict"]
        if not ids:
            print(__doc__)
            return 2
        today = datetime.date.today().isoformat()
        all_ok = True
        for cid in ids:
            p, name, _ = card_path(root, cid, overlays)
            if p is None:
                print(f"MISSING    {cid}")
                all_ok = False
                continue
            card = read_card(p)
            if card is None:
                print(f"MISSING    {cid}  (unreadable card)")
                all_ok = False
                continue
            meta = card[0]
            verdict, why = grade(meta, today)
            all_ok = all_ok and verdict == "EVIDENCE"
            mark = f"{meta.get('status', '?')}·{meta.get('confidence', '?')}"
            print(f"{verdict:<10} {cid}{tag(name)}  [{mark}]" + (f"  {why}" if why else ""))
        return 1 if (strict and not all_ok) else 0

    if cmd == "feeds":
        show_all = "--all" in rest
        names = [w for w in rest if w != "--all"]
        cards = [(p, parse(p)[0]) for _, _, p in all_cards(root, overlays)[0]]
        if not names:
            counts = {}
            for _, meta in cards:
                for f in feeds_of(meta):
                    counts[f] = counts.get(f, 0) + 1
            for f, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[: None if show_all else 40]:
                print(f"{n:>6}  {f}")
            return 0
        want = feed_key(" ".join(names))
        hits = [(p, m) for p, m in cards if want in feeds_of(m)]
        if not hits:
            print(f"no card lists '{want}' in feeds. Run `cgk.py feeds` for the names in use.")
            return 1
        by_domain = {}
        for p, m in hits:
            by_domain.setdefault(p.parent.name, []).append((p, m))
        print(f"{len(hits)} cards feed '{want}': " + ", ".join(f"{d} {len(v)}" for d, v in sorted(by_domain.items(), key=lambda kv: -len(kv[1]))))
        if show_all:
            for d, rows in sorted(by_domain.items()):
                for p, m in rows:
                    print(f"  {p.stem}  [{m.get('status', '?')}·{m.get('confidence', '?')}]")
        else:
            print("Add --all to list them, or search inside them with `cgk.py find <words>`.")
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
