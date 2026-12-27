# AI-798: Going back to the same taken bed again and again

**Type:** AI Play / Harness. **Status:** fixed (`9b6336da`, #74), tests only. Found on 2026-12-27 in `batch1_knight_022`.

**Seen:** Urzara wanted to sleep in the Fighters Guild of Anvil. She used the bed `0004F8CA`, no menu came, and she went to the same bed again, 11 times in all (turns 4798 to 4815 and 7705 to 7714) until the session stalled. Five other beds stood in the house.

**Cause:** the game says nothing when a bed has no free place, because somebody lies in it or has claimed it (`TESFurniture::Activate` just returns). The follow-up rule for sleeping took that for a failed try and began again with the nearest bed. In 156 recent sessions only this one ran into it.

**Fix, for every character:**
- A bed that was used without a menu counts as taken for 8 hours. It goes to the end of the list, and the rule tries the next one.
- The list of beds says that it is taken, and the moves show whose bed each one is.

**Code:** `vision.py` (`bed_taken`, `_beds`), `onward.py` (`_goes_on`, `_to_sleep_in`), `rt_play/moves.py`. **Tests:** `tests/test_play_onward.py`.
