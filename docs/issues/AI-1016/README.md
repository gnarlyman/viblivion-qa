**AI Play Issue** (land search, real time). `vanilla_new_evil_012` and `_013` died within three minutes at the same spot, at full health (131), inside a single "travel" to Fort Cedrian. `vanilla_new_evil_011` had gaps of 28 and 19 seconds near there.

**What happened:** the last step of each walk ran 1,334 and 2,248 frames (11 and 19 seconds). The harness was working out the way, the game ran on, and an enemy killed Veyrala meanwhile.

**Cause:** `Ground.way`, the search over open land where no path leads, looked at up to 40,000 corners with 16 moves each in plain Python. The survey, its refresh and the walk itself asked for the same way one after the other. A profiled lab (`lab_carry54`) spent 17.9 seconds in one stretch there.

**Fix:** the moves of a whole land cell are priced at once with numpy, and the last 16 answers are kept. 60 random walks give the same answers in 2.6 s instead of 22.7 s (slowest 0.25 s instead of 2.9 s). In `lab_carry56` the longest gap on the same walk was 3.5 s, and the walk stopped at the enemy (`hostile_near`).

**Left:** gaps of 2 to 3.5 seconds, spread over the lever, tracker and survey code.
