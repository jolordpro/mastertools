#!/usr/bin/env python3
"""Write and read the profile that the core rules are rendered from.

Usage (run with python3 -I):
  profile_tool.py path  [--profile FILE]
  profile_tool.py write [--profile FILE] [--name N] [--pronouns he|she|they|a/b/c]
                        [--tech-level none|some|daily|<own sentence>] [--banned-words "a, b"]
                        [--strictness full|light|minimal] [--force]
  profile_tool.py add   [--profile FILE] [--] "<preference>"   (a lone - reads it from stdin)
  profile_tool.py paste [--profile FILE]
  profile_tool.py on    [--profile FILE]

Profile path, in the order the start hook uses: --profile, else $CLAUDE_PLUGIN_OPTION_PROFILE,
else ${CLAUDE_CONFIG_DIR:-~/.claude}/profile.md. An empty value counts as unset.

write   refuses to replace an existing profile without --force. With --force it first keeps a
        copy as profile.md.bak (plus a dated profile.md.bak-YYYYMMDD-HHMMSS when an older .bak
        differs, so no earlier copy is lost) and carries over every field and block the five
        questions don't set. light and minimal write empty "## Block:" overrides, and an empty
        profile block switches that default block off. Any value given as a lone - is read from stdin.
add     appends one bullet to the house_rules block (no duplicates, at most HOUSE_CAP characters).
paste   prints a short version, at most PASTE_CAP characters, for the Claude chat apps.
on      lists the profile fields, which default blocks are on, and the rendered size of each rules part.

Standard library only. Exit codes: 0 ok, 1 refused (exists, duplicate, over the cap), 2 bad usage.
"""
import argparse
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render_rules  # noqa: E402  (same folder: parse_profile, values, render)
import rules_part  # noqa: E402

RULES = os.path.join(HERE, "..", "rules")
RULE_FILES = ("ALWAYS-ON.md", "MODEL-ROUTING.md")
HOUSE = "house_rules"
HOUSE_CAP = 1500
# Fields the five setup questions set; write --force carries every other field over.
ASKED = ("name", "pronouns", "tech_level", "banned_words", "strictness")
PASTE_CAP = 1500

# Default blocks each strictness switches off. privacy always stays on.
LIGHT_OFF = ("boards", "local_tips", "other_threads")
# in_use (delete, restart and temp-folder guards) stays on at every level, like privacy.
MINIMAL_OFF = LIGHT_OFF + ("ask_and_judge", "decide", "open_and_flags")
STRICTNESS = {"full": (), "light": LIGHT_OFF, "minimal": MINIMAL_OFF}

TECH_LEVELS = {
    "none": "{name} doesn't write code.",
    "some": "{name} reads some code but rarely writes it.",
    "daily": "{name} writes code daily; skip the basics.",
}
PRONOUN_SETS = {"he": "he/him/his", "she": "she/her/her", "they": "they/them/their"}

HEADER = (
    "# Profile\n\n"
    "Written by /mastertools-core:setup and read by the core rules at every session start.\n"
    "Edit it by hand at any time. profiles/EXAMPLE.md in Master Tools lists every field.\n\n"
)

# Neutral working lines for the chat-app paste: fresh wording, no private source text.
PASTE_LINES = (
    "Short lines and clear headings; no walls of text. At most one em dash per paragraph. No opening praise or preamble.",
    "Rank options and say which one is best and why. Ask one decision per question, recommended option first.",
    "Disagree early when something looks wrong. Keep what was said, what was inferred and what is suggested apart.",
    "Call nothing done or fixed without a check that could fail. Say \"not sure\" rather than guess.",
    "End longer answers with a short Next steps list.",
)


def profile_path(arg):
    if arg:
        return os.path.expanduser(arg)
    env = os.environ.get("CLAUDE_PLUGIN_OPTION_PROFILE", "")
    if env:
        return os.path.expanduser(env)
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "profile.md")


def one_line(text):
    # Keep a value on one line, and keep "{{" out so the renderer never reads it as a token.
    return re.sub(r"\s+", " ", (text or "")).replace("{{", "{").replace("}}", "}").strip()


def pronouns_value(raw):
    raw = one_line(raw).lower()
    if not raw:
        return ""
    if raw in PRONOUN_SETS:
        return PRONOUN_SETS[raw]
    parts = raw.split("/")
    if parts[0] in PRONOUN_SETS and len(parts) in (2, 3):
        # "she/her/hers" and "they/them/theirs" are common; the rules want the form used
        # before a noun ("her outcomes"), so a known set always stores the standard three.
        return PRONOUN_SETS[parts[0]]
    if len(parts) == 3 and all(parts):
        return raw
    raise ValueError(f"pronouns: use he, she, they or three forms like xe/xem/xyr, not {raw!r}")


def tech_value(raw, name):
    raw = one_line(raw)
    if raw.lower() in TECH_LEVELS:
        return TECH_LEVELS[raw.lower()].format(name=name or "The user")
    return raw


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def write_text(path, text):
    path = os.path.realpath(path)  # write through a symlinked profile to its target
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def block_text(bid, body_lines):
    return f"## Block: {bid}\n~~~\n" + "".join(l + "\n" for l in body_lines) + "~~~\n"


def house_lines(blocks):
    body = blocks.get(HOUSE)
    return body.split("\n") if body else None


def cmd_path(a):
    print(profile_path(a.profile))
    return 0


def from_stdin(value):
    """A lone - means: read the value from stdin (keeps shell quoting out of the way)."""
    return sys.stdin.read() if value == "-" else value


def keep_backup(path):
    """Copy path to path.bak; never overwrite an older .bak that differs (dated copy instead)."""
    bak = path + ".bak"
    old_bak = read_text(bak)
    if old_bak is not None and old_bak != read_text(path):
        dated = f"{bak}-{time.strftime('%Y%m%d-%H%M%S')}"
        n = 1
        while os.path.exists(dated):
            n += 1
            dated = f"{bak}-{time.strftime('%Y%m%d-%H%M%S')}-{n}"
        shutil.copy2(path, dated)
        return dated
    shutil.copy2(path, bak)
    return bak


def cmd_write(a):
    path = profile_path(a.profile)
    keys = ("name", "pronouns", "tech_level", "banned_words")
    if sum(getattr(a, k) == "-" for k in keys) > 1:
        print("profile_tool: only one value can be read from stdin (-) per write.", file=sys.stderr)
        return 2
    for key in keys:
        setattr(a, key, from_stdin(getattr(a, key)))
    old = read_text(path)
    if old is not None and not a.force:
        print(f"profile_tool: {path} exists; nothing written. Add --force to replace it "
              "(a copy is kept as profile.md.bak first).", file=sys.stderr)
        return 1
    try:
        pron = pronouns_value(a.pronouns)
    except ValueError as e:
        print(f"profile_tool: {e}", file=sys.stderr)
        return 2
    name = one_line(a.name)
    fields = [("name", name), ("pronouns", pron), ("tech_level", tech_value(a.tech_level, name)),
              ("banned_words", one_line(a.banned_words)), ("strictness", a.strictness)]
    old_fields, old_blocks = render_rules.parse_profile(path) if old is not None else ({}, {})
    fields += [(k, one_line(v)) for k, v in old_fields.items() if k not in ASKED]
    out = HEADER + "".join(f"{k}: {v}\n" for k, v in fields if v)
    for bid in STRICTNESS[a.strictness]:
        out += "\n" + block_text(bid, [])
    # Carry every old block over, except the empty strictness overrides the new level rewrites.
    # in_use is listed because earlier versions of this tool switched it off at minimal.
    switched = set(LIGHT_OFF) | set(MINIMAL_OFF) | {"in_use"}
    for bid, body in old_blocks.items():
        if bid in switched and not body.strip():
            continue
        if bid in STRICTNESS[a.strictness]:
            continue  # the new level switches it off; an old custom body would fight that
        out += "\n" + block_text(bid, body.split("\n") if body else [])
    copy = keep_backup(path) if old is not None else None
    write_text(path, out)
    print(f"Wrote {path}" + (f" (old copy: {copy})" if copy else ""))
    return 0


def norm(bullet):
    return re.sub(r"\s+", " ", bullet).strip().rstrip(".").casefold()


def set_block(text, bid, body_lines):
    """Replace block bid's body in text, or append the block at the end."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        m = re.match(r"^## Block:\s*([A-Za-z_]+)\s*$", line)
        if m and m.group(1).lower() == bid:
            j = i + 1
            while j < len(lines) and lines[j].strip() != "~~~":
                j += 1
            k = j + 1
            while k < len(lines) and lines[k].strip() != "~~~":
                k += 1
            if k >= len(lines):
                break  # unclosed block: append a fresh one instead
            return "\n".join(lines[:j + 1] + body_lines + lines[k:])
    if text and not text.endswith("\n"):
        text += "\n"
    return text + ("\n" if text else "") + block_text(bid, body_lines)


def cmd_add(a):
    path = profile_path(a.profile)
    pref = one_line(from_stdin(a.preference))
    pref = re.sub(r"^[-*]\s+", "", pref)
    if not pref or pref == "~~~":
        print("profile_tool: give the preference as text, e.g. add \"Use metric units.\"", file=sys.stderr)
        return 2
    text = read_text(path) or ""
    body = house_lines(render_rules.parse_profile(path)[1] if text else {}) or ["", "## House rules"]
    bullets = [l[2:] for l in body if l.startswith("- ")]
    if any(norm(b) == norm(pref) for b in bullets):
        print(f"Already in the house rules: {pref}")
        return 1
    new_body = body + [f"- {pref}"]
    size = len("\n".join(new_body))
    if size > HOUSE_CAP:
        print(f"profile_tool: not added. The house rules block would be {size} characters, over the "
              f"{HOUSE_CAP}-character cap. Shorten or remove a rule in {path} first.", file=sys.stderr)
        return 1
    write_text(path, set_block(text, HOUSE, new_body))
    print(f"Added to the house rules in {path}: {pref}")
    print(f"House rules: {size} of {HOUSE_CAP} characters used.")
    return 0


def merged(path):
    dfields, dblocks = render_rules.parse_profile(render_rules.DEFAULTS)
    pfields, pblocks = render_rules.parse_profile(path)
    return {**dfields, **pfields}, {**dblocks, **pblocks}, pfields, pblocks, dblocks


def cmd_paste(a):
    path = profile_path(a.profile)
    _, _, pf, pb, _ = merged(path)
    v = render_rules.values(pf, None)
    head = []
    if pf.get("name"):
        who = v["name"] + (f" ({pf['pronouns']})" if pf.get("pronouns") else "")
        head.append(f"Working with {who}.")
    if pf.get("tech_level"):
        head.append(pf["tech_level"] + " Explain technical things in plain words, concisely.")
    else:
        head.append("Explain technical things in plain words, concisely.")
    lines = head + list(PASTE_LINES)
    if pf.get("banned_words"):
        lines.append(f"Banned words: {pf['banned_words']}.")
    out = "\n".join(lines)
    rules = [l[2:] for l in (house_lines(pb) or []) if l.startswith("- ")]
    if rules:
        out += "\nHouse rules:"
        for n, r in enumerate(rules):
            more = len(rules) - n - 1
            tail = f"\n(+{more} more house rules in the profile)" if more else ""
            if len(out) + len(r) + 3 + len(tail) > PASTE_CAP:
                out += f"\n(+{len(rules) - n} more house rules in the profile)"
                break
            out += f"\n- {r}"
    if len(out) > PASTE_CAP:  # a long banned-word list or tech line
        out = out[:PASTE_CAP - 3].rstrip() + "..."
    print(out)
    return 0


def cmd_on(a):
    path = profile_path(a.profile)
    fields, blocks, pf, pb, db = merged(path)
    exists = os.path.isfile(path)
    print(f"Profile: {path}" + ("" if exists else " (not found: the rules speak of \"the user\")"))
    shown = {k: x for k, x in pf.items() if x}
    print("Fields set: " + (" · ".join(f"{k}={x}" for k, x in shown.items()) if shown else "none"))
    on = [b for b in db if blocks.get(b) and b not in pb]
    custom = [b for b in pb if pb[b]]
    off = [b for b in db if not blocks.get(b)]
    print("Default blocks on: " + (", ".join(on) or "none"))
    print("Own blocks: " + (", ".join(custom) or "none"))
    print("Default blocks off: " + (", ".join(off) or "none"))
    v = render_rules.values(fields, None)
    for name in RULE_FILES:
        text = read_text(os.path.join(RULES, name)) or ""
        out = render_rules.render(text, v, blocks, sys.platform)
        sizes = [len(rules_part.render(out, n)) for n in range(1, len(rules_part.parts(out)) + 1)]
        print(f"{name}: {len(sizes)} part{'s' if len(sizes) != 1 else ''}, " + ", ".join(f"part {i} {s:,} chars" for i, s in enumerate(sizes, 1)))
    return 0


def main(argv):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--profile", default="", help="profile file (default: see module help)")
    ap = argparse.ArgumentParser(prog="profile_tool.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("path", parents=[common]).set_defaults(fn=cmd_path)
    w = sub.add_parser("write", parents=[common])
    w.add_argument("--name", default="")
    w.add_argument("--pronouns", default="")
    w.add_argument("--tech-level", default="")
    w.add_argument("--banned-words", default="")
    w.add_argument("--strictness", choices=sorted(STRICTNESS), default="full")
    w.add_argument("--force", action="store_true")
    w.set_defaults(fn=cmd_write)
    ad = sub.add_parser("add", parents=[common])
    ad.add_argument("preference")
    ad.set_defaults(fn=cmd_add)
    sub.add_parser("paste", parents=[common]).set_defaults(fn=cmd_paste)
    sub.add_parser("on", parents=[common]).set_defaults(fn=cmd_on)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
