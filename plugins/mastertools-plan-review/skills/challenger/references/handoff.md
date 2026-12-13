# Challenger: output items 9 to 11, and unattended runs

9. **Lessons for other skills** — *(only when the pass taught something another
   skill should know)* one line each: the lesson, the skill it belongs to, and
   where to file it (the project's skill inbox or change queue). Don't edit the
   other skill from here.
10. **Handoff** — if the revised plan is headed for a build, this block, so a
   later shakedown run ingests it instead of re-deriving everything:

   ```
   HANDOFF → shakedown
   - Milestone: <what the build is heading toward, and when>
   - Audience: <who meets it, in what state>
   - Bar: <the named reference class>
   - Tier: <calibration tier used>
   - Bets taken: <reversible bets executed, one line each>
   - One-way doors approved: <owner-approved irreversible calls>
   - Accepted risks: <ledger ids>
   - Watch items: <the 1–3 places this plan most likely breaks in the
     build — shakedown probes these first>
   ```

11. **Ledger block** — only when there is no filesystem (see Ledger).

**When nobody can answer** (an overnight or unattended run): take the
recommended option on reversible calls, list every idea you skipped with a
one-line reason, and leave one-way doors and fixed calls listed for the owner,
never executed. Don't stop to wait for a reply.
