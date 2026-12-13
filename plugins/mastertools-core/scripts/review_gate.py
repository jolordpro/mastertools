#!/usr/bin/env python3
"""Review gate: no render before the review notes. Opt-in.

When the user's own message opens a line with /elevate or /motion-critique (bare, or with any
mastertools-<module>: prefix), or Claude loads either skill, render launches are denied until a
file holding that skill's note lines has been written. Probes and readouts still run: they are
part of looking. The user's "render now" (or "skip the notes") lifts the gate until the next ask,
and Claude loading the skill again doesn't re-arm it. An ask older than two hours no longer gates.

Off unless the user's profile has a non-empty `review_gate:` field. The profile is found the same
way the start hook finds it: $CLAUDE_PLUGIN_OPTION_PROFILE, else
${CLAUDE_CONFIG_DIR:-~/.claude}/profile.md. With the field missing or empty every subcommand
prints nothing.

Subcommands, each reading the hook's JSON on stdin:
  prompt         UserPromptSubmit: arm on the user's own /elevate or /motion-critique, lift on
                 "render now". Quoted or mid-sentence mentions, pasted text, and helper or peer
                 reports neither arm nor lift.
  skill          PostToolUse (Skill): arm when Claude loads elevate or motion-critique itself.
  wrote          PostToolUse (Write, Edit, MultiEdit, NotebookEdit, Bash): lift once the notes exist.
  gate           PreToolUse (Bash): deny a render launch while notes are owed.
  busy SESSION   prints "yes" while notes are owed (the compaction guard postpones then).

Fails open: any error prints nothing and exits 0, so a hook never breaks a session.
State: one JSON file per session in ${TMPDIR:-/tmp}/mastertools-review-gate.
"""
import json
import os
import re
import sys
import time

MAX_AGE = 2 * 3600  # an ask older than this no longer gates (the same valve as the compaction guard)

# Skills whose notes must exist before a render, and the lines that prove them. The lines are each
# skill's own output contract: elevate's "Read:" and "Calibration:" lines; motion-critique's
# "Owed checks" list, "Read in one line:" or "Verdict:" line.
GATED = {
    "elevate": [re.compile(r"(?m)^\W*Read:"), re.compile(r"(?m)^\W*Calibration:")],
    "motion-critique": [re.compile(r"(?mi)^\W*(Owed checks|Read in one line:|Verdict:)")],
}
PROOF = {"elevate": "a Read: line and a Calibration: line",
         "motion-critique": "an Owed checks list, a Read in one line: line or a Verdict: line"}

SKILLS = r"(elevate|motion-critique)"
PREFIX = r"(?:mastertools-[a-z0-9-]+:)?"
# The user's own command: the slash command opens a line of their words. A mention mid-sentence, in
# quotes or in backticks is talk about the skill, not an ask.
ASK = re.compile(r"(?m)^[ \t]*/" + PREFIX + SKILLS + r"\b")
COMMAND_TAG = re.compile(r"<command-name>\s*/?" + PREFIX + SKILLS + r"\s*</command-name>")
BODY_NAME = re.compile(r"(?m)^name:[ \t]*" + PREFIX + SKILLS + r"[ \t]*$"
                       r"|Base directory for this skill:[^\n]*[/\\]" + SKILLS + r"[/\\]?[ \t]*$")
OVERRIDE = re.compile(r"\b(render (it )?now|skip the (notes|pass))\b", re.I)
NEGATED = re.compile(r"\b(don['’]?t|do not|not|no|never|without)\s+$", re.I)

SKILL_BODY = re.compile(r"(?m)^---[ \t]*\n(?:[^\n]*\n){0,12}?name:[ \t]*\S|Base directory for this skill:")
# An unclosed block runs to the end of the prompt (\Z): safe, and it keeps the scan fast on many openers.
PASTED = re.compile(r"(?s)<pasted_content\b.*?(?:</pasted_content>|\Z)")
# Text the app puts into a prompt that the user did not type: helper and peer reports, session and
# task notices, reminders, command output.
NOT_USER_TAGS = ("agent-message", "cross-session-message", "teammate-message", "task-notification",
                 "system-reminder", "side-sessions-event", "ci-monitor-event", "event", "coordinator-task",
                 "webhook-payload", "local-command-stdout", "local-command-stderr", "bash-stdout", "bash-stderr")
# Only a tag that opens a line starts a block. Naming a tag mid-sentence keeps the rest of the words.
NOT_USER = re.compile(r"(?ms)^[ \t]*<(%s)(?![\w-]).*?(?:</\1>|\Z)" % "|".join(NOT_USER_TAGS))
HANDBACK = re.compile(r"(?s)\[Subagent hand-back\].*$")
ARGS = re.compile(r"(?s)\bARGUMENTS:[ \t]*(.*)$")

REMIND = (
    "mastertools-core review gate: {skills} owes its notes. Before any other work, write its owed steps into "
    "the checkpoint (its checks and output blocks, not only the next change). Renders are blocked until the "
    "notes are written to a file ({proof}). Probes and readouts still run. The user's \"render now\" lifts it."
)
DENY = (
    "mastertools-core review gate: the user asked for /{skill} {ago} min ago and its notes aren't written yet, "
    "so this render is blocked. Do the pass first (look at the frames, run any probes or readouts), then write "
    "the notes in the skill's output contract ({proof}) to a file. The gate lifts on that write. If the user "
    "asked to render without the pass, their words \"render now\" lift it."
)


OFF_WORDS = {"off", "no", "false", "none", "0"}


# --- opt-in ----------------------------------------------------------------------------------
def profile_path():
    p = os.environ.get("CLAUDE_PLUGIN_OPTION_PROFILE")
    if p:
        return p
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "profile.md")


def enabled():
    """True when the profile's fields (above the first "## " heading) hold a non-empty review_gate."""
    try:
        with open(profile_path(), encoding="utf-8") as f:
            text = f.read()
    except Exception:
        return False
    value = ""
    for line in text.splitlines():
        if line.startswith("## "):
            break
        m = re.match(r"^review_gate:\s*(.*)$", line, re.I)
        if m:
            value = m.group(1).strip()  # the last one wins, as render_rules.py reads fields
    # Words that mean "off" keep it off (render_rules.py drops the same words from the rules).
    return bool(value) and value.lower() not in OFF_WORDS


# --- state -----------------------------------------------------------------------------------
def state_dir():
    return os.path.join(os.environ.get("TMPDIR") or "/tmp", "mastertools-review-gate")


def path(session):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session or "unknown")
    return os.path.join(state_dir(), safe + ".json")


def load(session):
    try:
        with open(path(session)) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save(session, d):
    os.makedirs(state_dir(), exist_ok=True)
    p = path(session)
    tmp = p + ".%d.tmp" % os.getpid()
    with open(tmp, "w") as f:
        json.dump(d, f)
    os.replace(tmp, p)


def owed(d, now=None):
    """{skill: armed time} for gated skills whose notes are still owed and not too old."""
    now = now or time.time()
    o = d.get("owed")
    if not isinstance(o, dict):
        return {}
    return {k: t for k, t in o.items() if k in GATED and isinstance(t, (int, float)) and now - t < MAX_AGE}


def short(name):
    return (name or "").split(":")[-1].strip()


def arm(session, skills):
    d = load(session)
    o, seen = owed(d), d.get("seen") if isinstance(d.get("seen"), dict) else {}
    for s in skills:
        o[s] = time.time()
        seen.pop(s, None)        # each new ask needs new notes
    d["owed"], d["seen"] = o, seen
    save(session, d)


def context(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def remind_text(skills):
    names = sorted(set(skills))
    return REMIND.format(skills=" and ".join(names), proof="; ".join(PROOF[s] for s in names))


# --- the user's own words --------------------------------------------------------------------
def user_typed(prompt):
    """The prompt without pasted blocks and without what helpers, peers or the app put in it."""
    return HANDBACK.sub(" ", NOT_USER.sub(" ", PASTED.sub(" ", prompt)))


def asked_skills(typed):
    """Gated skills the user's own command asks for. Three forms count: the app's command tag, a slash
    command that arrived with its skill body expanded, and a slash command opening a line."""
    found = [m.group(1) for m in COMMAND_TAG.finditer(typed)]
    if SKILL_BODY.search(typed):
        m = BODY_NAME.search(typed)
        if m:
            found.append(m.group(1) or m.group(2))
    else:
        found += [m.group(1) for m in ASK.finditer(typed)]
    out = []
    for s in found:
        if s not in out:
            out.append(s)
    return out


def own_words(typed):
    """With an expanded skill body, only the text after "ARGUMENTS:" is the user's."""
    if SKILL_BODY.search(typed):
        m = ARGS.search(typed)
        return m.group(1) if m else ""
    return typed


def overridden(words):
    """"render now" / "skip the notes", unless negated ("don't render now")."""
    return any(not NEGATED.search(words[:m.start()]) for m in OVERRIDE.finditer(words))


def cmd_prompt(inp):
    session, prompt = inp.get("session_id"), inp.get("prompt") or ""
    if not isinstance(prompt, str):
        return
    typed = user_typed(prompt)
    skills = asked_skills(typed)
    if overridden(own_words(typed)):
        d = load(session)
        d["owed"], d["seen"] = {}, {}
        d["override"] = time.time()
        if skills:
            d["ask"] = d["override"]
        save(session, d)
        return
    if not skills:
        return
    d = load(session)
    d["ask"] = time.time()
    save(session, d)
    arm(session, skills)
    context("UserPromptSubmit", remind_text(skills))


def cmd_skill(inp):
    session = inp.get("session_id")
    s = short((inp.get("tool_input") or {}).get("skill"))
    if s not in GATED:
        return
    d = load(session)
    if d.get("override") and d["override"] >= d.get("ask", 0):
        return  # "render now" came after the latest ask: Claude loading the skill doesn't re-arm the gate
    arm(session, [s])
    context("PostToolUse", remind_text([s]))


def new_text(inp):
    """Only the text this tool call adds. Notes already in a file from an earlier round don't count."""
    ti = inp.get("tool_input") or {}
    parts = [ti.get(k) for k in ("content", "new_string", "new_source", "command")]
    parts += [e.get("new_string") for e in ti.get("edits") or [] if isinstance(e, dict)]
    return "\n".join(p for p in parts if isinstance(p, str))


def marks(skill, text):
    return {i for i, rx in enumerate(GATED[skill]) if rx.search(text)}


def cmd_wrote(inp):
    session = inp.get("session_id")
    d = load(session)
    o = owed(d)
    if not o:
        return
    text = new_text(inp)
    seen = d.get("seen") if isinstance(d.get("seen"), dict) else {}
    changed = False
    for s in o:
        got = marks(s, text)
        if not got:
            continue
        have = set(seen.get(s) or []) | got
        changed = True
        if len(have) == len(GATED[s]):
            d["owed"].pop(s, None)
            seen.pop(s, None)
        else:
            seen[s] = sorted(have)
    if changed:
        d["seen"] = seen
        save(session, d)


# --- render detection ------------------------------------------------------------------------
# aerender: -project, -comp, -rqindex and -output start a render; -help and -version only print
# (live test, aerender 26.5.3x9 "-help" usage text, 2026-12-13).
# Cinema 4D's Commandline renders with -render (https://forums.thinkboxsoftware.com/t/cinema-4d-linux-command-line-render/13650/16,
# accessed 2026-10-30, via the mastertools-c4d-redshift card c4d-commandline-linux-flags).
# redshiftCmdLine renders a .rs scene file; -listdevices only lists GPUs
# (https://help.maxon.net/r3d/cinema/en-us/Content/html/The+redshiftCmdLine+tool.html, accessed 2026-10-30,
# via the card redshift-cmdline-flags).
# c4dpy runs Python scripts: a script whose file name says "render" counts as a launch, any other
# script (a readout, a probe, a scene build) runs.
WRAPPERS = {"env", "nohup", "exec", "time", "command", "nice", "caffeinate", "timeout", "gtimeout", "stdbuf", "sudo"}
WRAP_ARG = {"nice": {"-n"}, "caffeinate": {"-t", "-w"}, "env": {"-u", "-C", "-S"}, "stdbuf": {"-i", "-o", "-e"},
            "timeout": {"-s", "-k", "--signal", "--kill-after"}, "gtimeout": {"-s", "-k"}}
SHELLS = {"bash", "sh", "zsh"}
AERENDER_ARGS = {"-project", "-teamproject", "-comp", "-rqindex", "-output"}
C4D_PROGRAMS = {"commandline", "cinema 4d", "cinema4d"}
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
OPS = set("();&|<>")
# Not a <<< here-string and not a shift such as $((1<<n)). cat<<EOF still counts. A false match that
# finds no closing line drops nothing (see strip_heredocs).
HEREDOC = re.compile(r"(?<![<$(\d])<<(?!<)-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def strip_heredocs(cmd):
    """Drop heredoc bodies: text fed to cat or python is data, not a command."""
    out, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for m in HEREDOC.finditer(line):
            tag = m.group(2)
            end = i
            while end < len(lines) and lines[end].strip() != tag:
                end += 1
            if end < len(lines):
                i = end + 1          # skip the body and its closing tag
            # No closing tag: not a heredoc after all, so the later lines stay commands.
    return "\n".join(out)


def segments(cmd):
    """Split a shell command into simple commands (lists of words)."""
    import shlex
    text = strip_heredocs(cmd).replace("\\\n", " ").replace("\n", " ; ")
    try:
        lx = shlex.shlex(text, posix=True, punctuation_chars=True)
        lx.whitespace_split = True
        toks = list(lx)
    except ValueError:
        toks = text.split()
    segs, cur, skip = [], [], False
    for t in toks:
        if t and set(t) <= OPS:
            if "<" in t or ">" in t:
                skip = True          # the next word is a redirect target
                continue
            if cur:
                segs.append(cur)
            cur = []
            continue
        if skip:
            skip = False
            continue
        cur.append(t)
    if cur:
        segs.append(cur)
    return segs


def program(words):
    """(program basename, args) after wrappers and VAR=val."""
    i = 0
    while i < len(words):
        w = words[i]
        base = os.path.basename(w)
        if base.lower().endswith(".exe"):
            base = base[:-4]         # Windows: aerender.exe, Commandline.exe
        if ASSIGN.match(w):
            i += 1
        elif base in WRAPPERS:
            i += 1
            while i < len(words) and (words[i].startswith("-") or ASSIGN.match(words[i])):
                i += 2 if words[i] in WRAP_ARG.get(base, ()) else 1
            if base in ("timeout", "gtimeout") and i < len(words):
                i += 1               # the duration
        else:
            return base, words[i + 1:]
    return "", []


def segment_renders(words, depth=0):
    prog, args = program(words)
    low = prog.lower()
    if low in SHELLS:
        for j, a in enumerate(args[:-1]):
            if a.startswith("-") and not a.startswith("--") and "c" in a:
                return depth < 3 and is_render(args[j + 1], depth + 1)
        return False
    if low == "aerender":
        return any(a.lower() in AERENDER_ARGS for a in args)
    if low in C4D_PROGRAMS or low.startswith("commandline"):
        return any(a.lower() == "-render" for a in args)
    if low.startswith("c4dpy"):
        if any(a.lower() == "-render" for a in args):
            return True
        scripts = [a for a in args if a.lower().endswith(".py")]
        return bool(scripts) and "render" in os.path.basename(scripts[0]).lower()
    if low.startswith("redshiftcmdline"):
        return any(a.lower().endswith(".rs") for a in args)
    return False


def is_render(cmd, depth=0):
    if not cmd or not isinstance(cmd, str):
        return False
    return any(segment_renders(seg, depth) for seg in segments(cmd))


def cmd_gate(inp):
    cmd = (inp.get("tool_input") or {}).get("command") or ""
    if not is_render(cmd):
        return
    d = load(inp.get("session_id"))
    seen = d.get("seen") if isinstance(d.get("seen"), dict) else {}
    # A command that writes the notes itself (a heredoc, then the launch) passes.
    o = {k: t for k, t in owed(d).items() if len(set(seen.get(k) or []) | marks(k, cmd)) < len(GATED[k])}
    if not o:
        return
    skill, t = min(o.items(), key=lambda kv: kv[1])
    reason = DENY.format(skill=skill, ago=max(0, int((time.time() - t) // 60)), proof=PROOF[skill])
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))


def main(argv):
    if len(argv) < 2 or not enabled():
        return
    sub = argv[1]
    if sub == "busy":
        if owed(load(argv[2] if len(argv) > 2 else "")):
            print("yes")
        return
    try:
        inp = json.load(sys.stdin)
    except Exception:
        return
    if not isinstance(inp, dict):
        return
    {"prompt": cmd_prompt, "skill": cmd_skill, "wrote": cmd_wrote, "gate": cmd_gate}.get(sub, lambda _: None)(inp)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except Exception:
        pass
    sys.exit(0)
