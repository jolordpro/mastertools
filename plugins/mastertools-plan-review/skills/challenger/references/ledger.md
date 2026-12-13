# Challenger: ledger rules

## No filesystem

No filesystem in this environment? Emit the ledger block as the report's last
item and ask the owner to paste it into the next run.

## Reading and writing

- **At calibration:** read prior entries from every skill. Anything with status
  `standing`, `closed`, `accepted-risk` or `deferred`, from any skill's prefix
  — a decision already made, a bet already declined, a risk already accepted
  or parked — is not re-raised unless its risk profile changed, and
  then you name what changed.
- **At converge:** open with a run line, then append what this pass settled —
  decisions made, bets declined, the named bar. Append-only; supersede prior
  entries by citing their id, never edit them away. Continue numbering from the
  highest `L-` id; write only `L-` entries.

```
- RUN · 2026-07-01 · challenger · tier: Full · anchor: plan v3
- L-014 · 2026-07-01 · challenger · bet-declined · "Kill the template gallery; ship one opinionated default" · closed
```

Fields: id · date · source · type · one-line summary · status. Types →
statuses: decision → standing|superseded(L-id); bet-declined →
closed|revisit-if(condition); accepted-risk → standing|escalated; bar →
standing|superseded(L-id). Other skills' entries (SD-, ST-, FT-) carry more
fields; read them, never rewrite them.
