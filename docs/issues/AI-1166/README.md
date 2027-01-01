**AI Play Issue.** `batch1_knight_216` (incident #517), t9-t155: the door to the Arena Bloodworks was refused eight times "only with full health", at 445 of 445.

**Cause:** `_arena_pit_unready` compared health with `peak_hp`, the most ever seen in the life (645 under a short-lived boost). Once boosted, full health never counts as full again. The planner then wanted a health scroll just to open the door.

**Fix:** it asks `care.target_hp`, which gives the real maximum and uses the old number only when the game does not tell one.
