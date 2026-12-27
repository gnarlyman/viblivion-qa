# AI-792: Told to reach a Restoration of 49 that practice could no longer reach

**Type:** AI Play / Planning. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), being played since `batch1_knight_020`. Found on 2026-12-27 in the career `batch1_knight` (Urzara, frozen batch code).

**Seen:** 94 percent ready for Kvatch for hours. Only a tenth hammer and Restoration (39 of 49) were missing. Her plans kept away from other things because of it.

**Cause:** two rules contradicted each other.
- The goal asked for Restoration 49.
- `practice` stops for good once a point takes more than 90 casts. For whoever does not have Restoration as a main skill, that is reached long before 49.
- Practicing Protect for Willpower was locked until Restoration 49 as well.

Elara and Veyra have it as a main skill and started at 35, so they never noticed.

**Rule now, for every character:** from rank 25 on (the first spells that heal in earnest) her healing is enough as soon as practice has become too slow. Readiness, goal, training advice and the practice for Willpower all ask the same function, `leveling.heals_enough`.

**The same with hammers** (`batch1_knight_020`, right after the first fix): readiness asks for ten, but from five on the list of goals said "enough for now" and never opened the goal again. With nine hammers, 1,137 gold and a shop in the same town she went on picking flowers. When nothing but hammers and carry weight is missing, buying them is the next step now (`preparation.only_hammers`). A life after Kvatch still makes do with five.

**Code:** `leveling.py`, `readiness.py`, `tracker.py`, `preparation.py`, `chores.py`, `goals/prepare_kvatch.json`. **Tests:** `tests/test_play_leveling.py`, `tests/test_play_tracker.py`.
