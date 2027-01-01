**Harness issue (AI play).** Found through incident #663 (`batch1_knight_228`, West Weald Inn `00027D5E`).

**What was seen:** steps 423, 424 and 427 (turns 6828-6896): three walks to the wooden exit `0002BA82` ended `timeout`. Urzara ran to and fro between (-387,-208) and (-704,-162) for 18 steps each time, with `replans 1` and `unstuck 0`.

**Cause:** the path turns a corner at (-519,-189), which counts as passed within 44 units. In the full inn each step lasted about twice as long (160 units). One step ended 51 units before the point and the next 109 behind it. `waypoint_passed` was asked only for the place where a step ends, so the point was never behind them. The guard `Bounce` looks within 80 units and did not see it: the turns were 320 apart.

**How often:** 111 chapters of the latest sessions of all six (76,808 walk steps): only these three walks. Any character can be hit whose steps last longer than usual.

**Fix:** `Walker.advance` asks the same rule for the whole of the last step (`_ran_over`). Where a point must be met (round something, onto a stair) nothing changes: there the walker slows down.

**Test:** the recorded path and step lengths (`tests/test_play_nav_walker.py`) fail without the change and pass with it.

**Also in that incident, not part of this:** persuasion by single menu clicks (steps 404-411), and `travel` to a Nirnroot outdoors `timeout` at step 435 (arrived at step 438).
