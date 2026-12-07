# Cold read: the brief for the reviewer

Every mode runs it last: Write, Update and fenced or private (inside the project). Start a fresh `opus-reviewer` helper. Give it only:
- the new or changed handoff files;
- the sources they name;
- the project's checkpoint (`PROGRESS.md`, its `## Now` and its newest 30 lines), the folders section 8 names, and any `_INBOX`, `inbox` or `drops` folder under them;
- the output of `handoff_lint.py <folder> --plans <plan files> --project <project folder>`.

Ask it three questions, each finding with file and a quoted phrase (line numbers move in growing files):
1. "What will the next session get wrong?"
2. "What does the project hold that the handoff doesn't mention?" It lists each file or folder newer than the last handoff that the handoff doesn't name.
3. "Run section 4 on paper." It writes out every step to the definition of done as commands or edits, using only the handoff. For each step: the file it touches, who owns that file, whether a peer must be told first, the output, the bar, what to do on a first and a second failure. A step it can't write is a finding.

Checklist, each item checked against the disk, not the handoff's own words:
- Does the next action still start where section 4 says (file exists, branch checked out, command runs)?
- Do git state, installed versions and deployed copies match what section 8 claims?
- Does the asset map say where each version of each deliverable lives and which one the current cut or build uses?
- Is any interrupted run called done or passing?
- Do clock times match commit and file times? Are pids and app states probed at write time?
- Are the done criteria quoted from their source, and do they name the build they apply to?
- Is every open decision from the project's lists accounted for? Is each one in section 6 unanswered, doable, and owned by this thread?
- Is any id offered in section 4 cut or limited by a newer ruling?
- Is any item called final or approved without a quote of who said so?
- Is each "safe to re-run" backed by a test?
- Does any needed fixture live only in `/tmp` or a scratchpad with no rebuild script?
- Is any 🔴 already settled elsewhere (then retire it)?
- Does every peer that must know about a change appear in the "Who must know" list, with the message sent or owed?
- Does each quote of the user match a `[USER]` line, or say who relayed it?

At 10 or more compactions, also run a Standard challenger pass on the handoff: long threads hide the most.

Fix each finding or note it in section 10.
