# Profile · example

Your own facts, read by the core rules at the start of every session. Shared rules never name you; this file does.
Copy it to ~/.claude/profile.md (or anywhere, then point mastertools-core's Profile setting at it), fill in what you want, delete what you don't. Anything left out uses plugins/mastertools-core/rules/DEFAULTS.md.
More fields, each optional: repo_media, rule_prs, aside_where, check_skills, copy_check, main_model, effort_line, plan_agent. DEFAULTS.md shows what each one replaces. usage_extra has no default; leave it out if unused.

name: Sam
pronouns: they/them/their
tech_level: Sam writes code daily; skip the basics.
banned_words: synergy, leverage, utilize
handover: Hand over each finished file as its full path, in its own code block.

## Block: privacy
~~~
## Private data
- **Client work stays private.** Client names and files never leave their project folders.

~~~
