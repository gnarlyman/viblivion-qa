# AI-804: Went to a door to get away, stood at it, and did something else

**Type:** AI Play / Navigation. **Status:** fixed (`9b6336da`, #74), tests only. Found on 2026-12-27 in `batch1_knight_033` (Urzara).

**Seen:** with Gable the Traitor and two ghosts at her heels she chose the ladder to the Upper Deck of the Emma May and reached it with 208 of 288 health. The next decision was to look up where Blackwood lies. By then a ghost stood between her and the ladder, and she was down to 101 health before she got to heal.

**How often:** in 120 arrivals at a door or gate with an enemy within 900 units (all `batch1_*` and `rt_*` sessions), 64 were followed by going through and 56 by something else.

**Cause:** with enemies near, the next step was always a new decision. The rule that uses a switch at once "whoever is about" (AI-693) did not hold for doors.

**Fix, for every character and driver:** a door to another place that she went to, or that lies on a run past enemies, is gone through as soon as she stands at it. It stays her decision when the door is locked, forbidden or leads into Oblivion, when somebody stands before it, and when a companion is still fighting.

**Not covered:** gates within one place. `batch1_neutral_030` went to the same gate eight times.

**Code:** `onward.py` (`_press`). **Test:** `test_play_onward.py`.
