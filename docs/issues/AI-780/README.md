# AI-780: The way out was not on the list

**Type:** AI Play / rt-play decisions. **Status:** fixed in code and tests, seen in `emma_lab_4`: from the same place she got off the ship and to Bravil. Found on 2026-12-26 in `batch1_knight_010`.

**Seen:** Urzara fled from Gable the Traitor through the Emma May. She stood at the way off the ship twice, with the door under the crosshair, and was told "activate it now". No such move was on her list, so she turned back and died in the fight.

**Cause:** a move that was done three times lately leaves the list for a while. `activate` has no target in its text, so all doors counted as the same move. Three ladders and a trap door had used it up. The other row for the door ("Go through ...") is left out while the door is under the crosshair, because `activate` stands for it.

In 178 sessions the door under the crosshair was missing from the list 5 of 129 times with an enemy near: four times here, once in `rt_life_45`.

**Fix, for every character:** `activate` counts for the thing it is used on (`RtPilot._what`).

**Tests:** `tests/test_rt_play_life.py`.
