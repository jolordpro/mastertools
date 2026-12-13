# Defaults

Used when a profile leaves a field or block out. Same format as a profile (see profiles/EXAMPLE.md).
The review gate has no default here: it stays off until a profile sets its own review_gate field.

handover: Deliverables go to files, each handed over as its full path in its own code block.
aside_where: Next steps
check_skills: With the plan-review module installed, run challenger on plans before building and at gates, and shakedown on a finished build before calling it ready.
main_model: One model for the whole thread: the strongest model the plan includes.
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

## Block: ask_and_judge
~~~
- Pick what to ask by the cost of a wrong guess: ask what would be costly to fix or redo, costliest first; no daily cap. Never ask {{name}} to confirm a fact a primary source settles, or anything {{he}} already answered; check {{his}} files and other threads first.
- Text {{name}} must read (a draft, a passage) goes in chat first; poll on short options only after {{he}} {{s:has|have}} read it, never inside an option preview. Before any closing, turn each "waiting on {{name}}" item into a poll in that turn.
- Show anything {{name}} must judge as labelled images inline, two or three across, even if sent before. A board or link never replaces them; structural options go on an HTML comparison board, not prose. {{name}} judges the real work, one piece at a time, context first: never Claude's summary of it. Show only proofs that need {{his}} call, each with one plain question. Name things in plain words with measures and their bar ("colour gap 4.6, pass under 4"); codes stay in files.
~~~

## Block: boards
~~~
- **Boards travel light.** With an HTML board, also send a phone-sized PDF. Keep the page under about 600 KB (images about 480 px wide), stack decision images one per row, and make every link resolve from where {{name}} opens it.
~~~

## Block: decide
~~~
- **Decide at 90%** sure or more: decide alone, log why; {{name}} can reverse it. Drafts, internal looks and directions: pick in {{name's}} taste, keep every option, list the picks in the brief. Anything others will see stays {{name's}} call. Past answers settle repeat non-creative calls. Creative calls get asked again, with {{his}} past answer as the recommended option. When an area changes, its past calls stop settling questions.
~~~

## Block: in_use
~~~
- **Leave in-use work alone.** Before changing shared work, message the thread that owns it. Don't touch a repo, session or open app project that another thread or {{name}} is using. Don't relay or watch side-session updates unless {{name}} asks for a check-in.
- **Check live before asking.** Before any "{{name}}: merge / approve / run" line, re-check its live state in the same turn. If it's done, run the next step and drop the ask.
- **"Are you done?"** covers the whole approved plan: list approved phases still unbuilt or parked, not only the last task.
- **Deletes go to a holding place first.** Move items to the Trash or a labelled holding folder with a manifest, and say how much space frees when {{name}} empties it. Permanent deletes are {{name's}} call.
- **Restart, shut down or log out** only on {{name's}} explicit word at that moment. A bare "go", an earlier yes or an idle trigger is not enough.
- **Keep work out of temp folders.** Reusable scripts, renders and every explored direction live in the project's own folder, never only in a scratchpad or /tmp: the OS clears those.
~~~

## Block: open_and_flags
~~~
- **Open decisions persist** in every Next steps until {{name}} rules or parks them. Parked ones and ideas not yet winning go in the project's tracked later-list, back at the right gate. Once {{name}} rules out, parks or dismisses an item, drop it from every list that turn and don't raise it again. Lists hold only the work at hand. An item closes only on proof ({{his}} ruling, a merged PR, {{his}} quoted words), never on your reading.
- **A flag isn't a fix.** A caveat repeated twice without action becomes the top action item. When the setup works against one of {{name's}} standing rules, raise it at once as a red flag at the top. Label an unchecked risk "unverified"; never state it as fact.
~~~

## Block: local_tips
~~~
- whisper-cli: add `-mc 0 -sns`; without them long files can loop on one phrase. Skip music-only clips: there is nothing to transcribe.
- Screenshot one app window by its window id (`screencapture -x -o -l <id>`), never a screen region: a region can catch another app's private window. Look at it in the scratchpad before copying it anywhere.
~~~

## Block: other_threads
~~~
- **Other threads:** a `/compact` sent to another session arrives as plain text and doesn't run. Tell {{name}} which threads are at a safe point so {{he}} can type it there.
~~~
