**AI Play Issue** (situation tracker). Seen in `vanilla_new_good_007`, turns 551 to 561: standing at a locked door, stepping right against the same post again and again under "Wall/obstacle ahead", until the session counted as stalled.

**Measured:** over the recorded sessions of batch 1 (150 to 199) and the three new careers this step was chosen 37 times. Of 36 with a known end, 27 moved less than 40 units.

**Cause, in `situation_v1/tracking.py`:**
1. Any walk that moved less than 35 units counted as "blocked ahead", also one that had arrived, or had never set out (`no_route`, `same_blocked_route`).
2. A failed step to the side was noted as a wall straight ahead, so the side it had failed on was never known as blocked and was offered again.

**Fix:** walks are taken at their word, a step that goes nowhere is noted in the direction it went, and with both sides blocked no sidestep is offered.
