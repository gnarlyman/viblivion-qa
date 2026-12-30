**AI Play Issue.** `batch1_knight_156` ended with `KeyError: 'can_approach'` at 06:10 on 2026-12-30, turn 4154 (`errors.jsonl`). The game (PID 18104) went down with the session. The career started again by itself from the last save.

**Cause:** regression of #269. When a search indoors finds nothing, a quest spot in the same building was put before the ways out as a raw row, without `can_approach`. With an enemy near, the list is shown again as it is, and `vision.compact` failed on that row. Choosing that option would have failed the same way.

**Fix:** `vision.laid_out` makes every option, for the search and for these spots.
