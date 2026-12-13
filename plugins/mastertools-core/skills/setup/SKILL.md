---
name: setup
description: >-
  Sets up the profile that the Master Tools core rules are rendered from, and
  checks the tools the modules call. Runs only when the user types
  /mastertools-core:setup, never on its own. With no argument it asks five
  questions (name, pronouns, tech level, banned words, how strict the rules
  should be), writes the profile, prints what is now on and runs the doctor.
  "add <preference>" appends one house rule to the profile. "paste" prints a
  short version of the profile to paste into the Claude chat apps. "doctor"
  lists any missing outside tool with the command that installs it. Edits only
  the user's own profile file.
disable-model-invocation: true
argument-hint: "[add <preference> | paste | doctor]"
---

# Setup

Run this only because the user typed `/mastertools-core:setup`. It edits one file: the user's own profile. It never touches a repository, never commits and never opens a review request.

Arguments: `$ARGUMENTS`

## Scripts and the profile path

- Profile tool: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/profile_tool.py"`
- Doctor: `python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/doctor.py"`
- Profile setting from the plugin's options: `${user_config.profile}`

If the profile setting above is a file path, add `--profile "<that path>"` to every profile tool command. If it is empty, or still shows as an unfilled `user_config` placeholder, leave `--profile` out: the tool then picks the same file the start hook reads (`$CLAUDE_PLUGIN_OPTION_PROFILE`, else `profile.md` in the Claude config folder). Run `profile_tool.py path` first and use the path it prints in every message to the user.

## Mode by argument

Read the first word of the arguments.

### No argument: first run

1. Run `profile_tool.py path`. If that file exists, show its field lines (`name`, `pronouns`, `tech_level`, `banned_words`, `strictness`) and ask one poll: **Keep it** (recommended: house rules and hand edits stay as they are) or **Replace it** (a copy is kept as `profile.md.bak`, with a dated copy when an older `.bak` differs; every other field and block, house rules included, carries over). On Keep, skip to step 4.
2. Ask five questions, one poll each, the recommended option first with its reason. Offer a free-text answer where a poll can't hold it.
   1. **Name** the rules should use. Recommended: the first name the user goes by. Leaving it out makes the rules speak of "the user".
   2. **Pronouns**: they/them (recommended when unknown), he/him, she/her, or three custom forms such as `xe/xem/xyr`. The third custom form is the one used before a noun (`xyr`, as in "xyr files", not `xyrs`). For he, she and they the tool stores the standard set (`she/her/her`) even when the answer is typed as `she/her/hers`.
   3. **Tech level**: `none` (doesn't write code: plain-word explanations; recommended when unsure), `some` (reads some code), `daily` (writes code daily: skip the basics), or a sentence of the user's own.
   4. **Banned words**: words never to use in prose, comma-separated. Recommended: none to start; add more later with `add`.
   5. **How strict**:
      - **Full** (recommended for long creative projects): every default rule block on.
      - **Light**: switches off the phone-PDF rule for HTML boards, the local transcription and screenshot tips, and the note about sending `/compact` to other threads.
      - **Minimal**: Light, plus switches off the question-asking and judging habits, the decide-at-90% block, and the open-decisions and red-flag block. The private-data rule, the delete, restart and temp-folder guards, and the core writing and checking rules stay on at every level.
3. Write it:
   `profile_tool.py write --name='<name>' --pronouns='<pronouns>' --tech-level='<level or sentence>' --banned-words='<words>' --strictness=<full|light|minimal>`
   Put each answer in single quotes joined to its flag with `=`, and write any `'` inside an answer as `'\''`. Single quotes stop the shell from expanding `$`, backticks and `"`, and the `=` form keeps an answer that starts with a dash from being read as a flag. Add `--force` only after the user chose **Replace it** in step 1. Leave out any flag whose answer was left blank.
4. Print what is now on: run `profile_tool.py on` and show its output in one code block.
5. Run the doctor (see below).
6. Close in three short lines: the profile path, that the new rules load at the start of the next session, and that `/mastertools-core:setup add <preference>` adds a house rule.

### `add <preference>`

Pass the text through stdin with a quoted heredoc, so the shell expands nothing (`$`, backticks and quotes stay as typed) and a leading dash is never read as a flag:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/profile_tool.py" add -- - <<'EOF'
<the rest of the arguments, word for word>
EOF
```

When the profile setting is a path, put `--profile "<that path>"` after `add` and before `--`. Show the tool's output. If it says the rule is already there or the house rules are full (1,500 characters), say so plainly and stop: never trim or reword other rules to make room. The rule loads at the next session start.

### `paste`

Run `profile_tool.py paste` and print its output in one code block, with one line above it: paste this into the custom instructions or a project's instructions in the Claude chat apps. Nothing else.

### `doctor`

Run the doctor. It prints one line per missing tool (`missing <tool> · needed by <module and skill> · fix: <command>`), or one `all tools found` line naming the platform. Show the lines as they are. For each fix, say what it installs; run none of them unless the user asks. A fix with `--break-system-packages` comes from an externally managed Python (PEP 668): say that it installs into the user's own folder, and offer a virtual environment as the alternative.

### Anything else

Say which modes exist (none, `add <preference>`, `paste`, `doctor`) in one line and stop.
