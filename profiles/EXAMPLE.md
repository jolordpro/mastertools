# Profile · example

One person's own facts, read by the core rules at the start of every session. Shared rules never name anyone; this file does.
`/mastertools-core:setup` writes this file after five short questions. To write it by hand instead, copy it to ~/.claude/profile.md (or anywhere, then point mastertools-core's Profile setting at it), fill in what matters and delete the rest. Anything left out uses plugins/mastertools-core/rules/DEFAULTS.md.
More fields, each optional: repo_media, rule_prs, aside_where, check_skills, copy_check, main_model, effort_line, plan_agent. DEFAULTS.md shows what each one replaces. usage_extra and review_gate have no default; leave them out if unused. Any non-empty review_gate (for example `review_gate: on`) turns on the review gate: after an /elevate or /motion-critique ask, render commands wait until that skill's notes are written.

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

## Block: house_rules
~~~
## House rules
- Use metric units in every measurement.
- Name files with the date first, as YYYY-MM-DD.
~~~
