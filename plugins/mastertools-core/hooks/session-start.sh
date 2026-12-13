#!/bin/sh
# The always-on and model-routing rules print from their own commands (scripts/render_rules.py --part N):
# Claude Code keeps only 10,000 characters of each hook command's output, so this script must stay under that too.
# After a compaction it also prints the project's checkpoint (the "## Now" section of PROGRESS.md), so the work resumes exactly.
# In a folder with an open sequence build (buildplan/), it prints "Use Skill(sequence) to resume it" and the checkpoint on every start
# plus a line for a gate card left open in buildplan/GATE.md. A done or parked build prints nothing.
# Never fails the session: missing files or tools print nothing.
# Hard cap on everything this script prints, whatever its parts add up to: it reruns itself through head.
if [ -z "${OSKIT_START_INNER:-}" ]; then
  OSKIT_START_INNER=1 sh "$0" | head -c 9000
  exit 0
fi
ROOT="${CLAUDE_PLUGIN_ROOT:-$(dirname "$0")/..}"
INPUT=$(cat 2>/dev/null || true)

# Print a "## Now" checkpoint. When it is long, keep its first lines (phase, next step) and its newest lines,
# so two checkpoints in one start still stay under the cap. $1 = the section, $2 = the PROGRESS.md it came from.
print_now() {
  if [ "$(printf '%s' "$1" | wc -c)" -le 3000 ]; then printf '%s\n' "$1"; return; fi
  echo "(This checkpoint is long, so only its first and newest lines are below. Read the whole \"## Now\" section of $2 before acting.)"
  printf '%s\n' "$1" | awk '{l[NR]=substr($0,1,1000)} END{
    h=0; t=0; for(i=1;i<=NR;i++){t+=length(l[i])+1; if(t>1000) break; h=i}
    s=NR+1; t=0; for(i=NR;i>h;i--){t+=length(l[i])+1; if(t>1800) break; s=i}
    if(h==0 && s>NR) s=NR
    for(i=1;i<=h;i++) print l[i]
    if(s>h+1) print "..."
    for(i=s;i<=NR;i++) print l[i]}'
}
command -v jq >/dev/null 2>&1 || exit 0
SOURCE=$(printf '%s' "$INPUT" | jq -r '.source // empty' 2>/dev/null)
CWD=$(printf '%s' "$INPUT" | jq -r '.cwd // empty' 2>/dev/null)
MODEL=$(printf '%s' "$INPUT" | jq -r '.model // empty' 2>/dev/null)

# Routing note: speak only when the user's own profile sets main_model, that setting names a model
# family, and this session's model family is not among the words of the setting.
# The session's family comes from its model id (claude-<family>-..., or a bare alias such as "opus"),
# so a setting that names a new family matches without any list edit.
# No profile, no main_model, no family named in it, or no model in the input: say nothing.
# The profile is found the same way hooks.json finds it for the rules commands.
PROFILE="${CLAUDE_PLUGIN_OPTION_PROFILE:-${CLAUDE_CONFIG_DIR:-$HOME/.claude}/profile.md}"
if [ -n "$MODEL" ] && [ -f "$PROFILE" ]; then
  # Fields sit above the first "## " heading, one "name: value" per line; the last main_model line wins
  # (as render_rules.py reads them).
  WANT=$(awk '/^## /{exit} tolower($0) ~ /^main_model:/{v=$0; sub(/^[^:]*:[ \t]*/, "", v); sub(/[ \t]+$/, "", v); w=v} END{print w}' "$PROFILE" 2>/dev/null)
  WL=$(printf '%s\n' "$WANT" | tr 'A-Z' 'a-z')
  LOWER=$(printf '%s' "$MODEL" | tr 'A-Z' 'a-z')
  # This session's family: the first word after "claude-" (older ids put version numbers first).
  FAMILY=$(printf '%s\n' "$LOWER" | grep -oE 'claude-([0-9]+-)*[a-z]+' | head -n 1 | sed -E 's/^claude-([0-9]+-)*//')
  [ -z "$FAMILY" ] && printf '%s' "$LOWER" | grep -qxE '[a-z]+' && FAMILY="$LOWER"
  # Does the setting name another family at all? A claude-<family> id or a known family word. This short list only
  # tells "Opus for the whole thread" from "the strongest model"; matching the session never depends on it.
  NAMED=$( { printf '%s\n' "$WL" | grep -oE 'claude-[a-z]+' | sed 's/^claude-//'
             printf '%s\n' "$WL" | grep -oE '[a-z]+' | grep -xE 'opus|sonnet|haiku|fable'; } | sort -u)
  if [ -n "$FAMILY" ] && [ -n "$WL" ] && ! printf '%s\n' "$WL" | grep -qwF "$FAMILY" && [ -n "$NAMED" ]; then
    # Quote at most 300 characters of each, so a long setting can't crowd the checkpoint out of the cap.
    echo "Routing note: this session's main model is \"$(printf '%s' "$MODEL" | cut -c1-300)\", but the profile's main_model setting says: \"$(printf '%s' "$WANT" | cut -c1-300)\". If this is substantive work, mention it to the user once."
  fi
fi

# A sequence build in this folder or one above it. Its status lives in buildplan/: the "status:"
# field on the first "Sequence:" line of BRIEF.md (Full) or CARD.md (Lite). Only an open status
# (planned, building) prints; done, parked or no status prints nothing. After a compaction in the
# build's own folder the compaction block below prints the checkpoint, so only the resume line prints here.
D="${CWD:-}"
while [ -n "$D" ] && [ "$D" != "/" ] && [ "$D" != "$HOME" ]; do
  if [ -f "$D/buildplan/BRIEF.md" ] || [ -f "$D/buildplan/CARD.md" ]; then
    F="$D/buildplan/CARD.md"
    [ -f "$D/buildplan/BRIEF.md" ] && F="$D/buildplan/BRIEF.md"
    LINE=$(grep -m1 '^Sequence: ' "$F" 2>/dev/null)
    STATUS=$(printf '%s' "$LINE" | sed -n 's/.*[Ss]tatus: *\([A-Za-z]*\).*/\1/p' | tr A-Z a-z)
    case "$STATUS" in
      planned|building)
        NOW=""
        [ -f "$D/PROGRESS.md" ] && NOW=$(awk '/^## Now/{f=1; print; next} f && /^## /{exit} f{print}' "$D/PROGRESS.md" 2>/dev/null)
        echo "A build is in progress here. Use Skill(sequence) to resume it."
        if [ "$SOURCE" = "compact" ] && [ "$D" = "$CWD" ]; then :
        elif [ "$F" = "$D/buildplan/CARD.md" ]; then
          echo "Lite sequence build open at $D. Read buildplan/CARD.md before acting: $LINE"
        elif printf '%s\n' "$NOW" | grep -q '^Sequence:'; then
          echo "Sequence build in progress at $D. Resume from this checkpoint; re-ask nothing a gate approved:"
          print_now "$NOW" "$D/PROGRESS.md"
        else
          echo "Sequence build open at $D ($LINE), with no \"Sequence:\" line in PROGRESS.md's \"## Now\". Read buildplan/ before acting."
        fi
        GATE=$(grep -i -m1 '^Gate .* status: *open' "$D/buildplan/GATE.md" 2>/dev/null | cut -c1-500)
        # A gate card left for the user while they were away: name it on every start, so it never waits unseen.
        [ -n "$GATE" ] && echo "A gate card is waiting for the user at $D/buildplan/GATE.md: $GATE. Show it to them before other build work."
        ;;
    esac
    break
  fi
  D=$(dirname "$D")
done

if [ "$SOURCE" = "compact" ]; then
  P="${CWD:-.}/PROGRESS.md"
  echo "Context was just compacted. Resume from the checkpoint below and re-check the live state before changing anything."
  if [ -f "$P" ]; then
    NOW=$(awk '/^## Now/{f=1; print; next} f && /^## /{exit} f{print}' "$P" 2>/dev/null)
    if [ -n "$NOW" ]; then echo "Checkpoint from $P:"; print_now "$NOW" "$P"
    else echo "$P has no \"## Now\" section; read the whole file before continuing."; fi
  else
    echo "No PROGRESS.md in $CWD. Rebuild the current step from the compaction summary, then write a checkpoint before going on."
  fi
fi
exit 0
