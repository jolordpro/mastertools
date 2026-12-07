# Defaults

Used when a profile leaves a field or block out. Same format as a profile (see profiles/EXAMPLE.md).

handover: Deliverables go to files, each handed over as its full path in its own code block.
aside_where: Next steps
check_skills: With the plan-review module installed, run challenger on plans before building and at gates, and shakedown on a finished build before calling it ready.
main_model: One model for the whole thread: Opus where the plan includes it, else the strongest one available.
effort_line: Effort is how hard Claude thinks before it answers, set per session from low to xhigh. Plan at high, run the challenger pass (the plan-review module's pressure test) at xhigh, build at medium, check at high. A session can't change its own effort, so remind the user when the phase changes.
plan_agent: Skip the built-in Plan agent: it starts without this conversation, so its plans miss what was already agreed.
copy_check: cut what only matters inside the work; before publishing, a fresh helper traces every claim.
audit_start: ; a large audit, with shakedown when the plan-review module is installed
lean_auto: , at any time
count_work: Count uncommitted work with `git add -A --dry-run` plus `git diff --cached --name-only` for what's already staged, not `git status`, which folds new folders into one line.
checkpoint_where: keep a `## Now` section at the top of the project's `PROGRESS.md`. It
between_files: `PROGRESS.md`
repo_media: Render frames, texture caches and generated QC runs stay out of git; the files stay in the project folder.
rule_prs: Base every pull request on the default branch, never on another PR's branch; when two touch the same version line, rebase the second after the first merges.

## Block: privacy
~~~
## Private data
- **Private stays private.** Anything the user calls private stays in its own project folder: never in shared rules, plugins, the knowledge base or anything public.

~~~
