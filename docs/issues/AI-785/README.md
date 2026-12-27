# AI-785: Fled into a dead end, with the way out on the list

**Type:** AI Play / Fleeing. **Status:** fixed in code and tests, seen in `emma_lab_7` and `emma_lab_8`. Found on 2026-12-26 in `emma_lab_6`.

**Seen:** Urzara ran from Gable the Traitor, whom she cannot kill. On the upper deck of the Emma May she had three doors to run to: a wooden door, the broken hull and a ladder. She made for the hull, which leads outside. The first blow on the way ended the walk. Then she took the ladder to the captain's cabin, which has no other way out, and lost 130 health there. On her last walk to the hull each blow ended the walk again, 249 units before it.

**Cause:**

- The list told only the names of the doors.
- A walk to a door ends at the first loss of 5 health, also when she is running for her life.

**Fix, for every character and driver:**

- A door inside a building is marked when it leads outside, and when the rooms behind it have no other way out (`world.dead_end`). The game's data says so for all 3,283 doors between rooms: 943 lead outside, 527 into a dead end.
- The way outside comes first among the places to run to, a dead end last (`situation_v1/tactics.py`).
- Running to a door goes past enemies, and drinks on the way when she is nearly dead (`situation_v1/options.py`).

**Checked live,** from the save in which she had 68 health and Gable behind her: twice out of the ship, after 5 and after 9 moves, with 78 and 89 health. In `emma_lab_7` she reached Bravil and was back at full health. In `emma_lab_8` she outran him on the road and had 193 of 200 health. The same save without this fix: once out (`emma_lab_4`), once dead (`emma_lab_6`).

**Tests:** `tests/test_situation_v1.py`, `tests/test_play_world.py`, `tests/test_rt_play_life.py`.
