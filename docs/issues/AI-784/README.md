# AI-784: She was not allowed to run from a fight she could not win

**Type:** AI Play / Fleeing. **Status:** fixed in code and tests, seen in `emma_lab_7` and `emma_lab_8`. Found on 2026-12-26 in `batch1_knight_003`, `batch1_neutral_011` and `emma_lab_3`.

**Seen:** with little health left she wanted to run, and the answer was "refused: fight here". In the recorded sessions that happened in six fights. By the count of blows only one could be won, and she won it. Of the five others she died in four (`batch1_knight_003`, `rt_life_41`, `rt_shara_60`, `rt_shara_63`) and won one all the same (`fort_lab_2`).

**Cause:** when running has not helped a few times, a rule tells her to stand and fight instead (AI-317). It did not ask whether that fight could be won.

Two more faults in the same flights:

- The escape along the road stopped after a few steps, at the very enemy she ran from (`emma_lab_3`, twice).
- The road to safety was always "path to Chorrol", also from the coast near Leyawiin.

**Fix, for every character and driver:**

- Running is refused only where standing wins: her health lasts longer than theirs, counted with the blows of this fight and with their healing (`prospects.too_much`, `session._trapped_flight`).
- The escape along the road goes past enemies (`situation_v1/options.py`).
- It leads to the nearest town (`world.nearest_town`).
- The planner is told to name a place outside or a town when she has to get away, never one deeper in.

**Checked:** on the six recorded fights the new count allows the five flights and refuses the one that was won.

**Tests:** `tests/test_play_prospects.py`, `tests/test_play_retreat_chase.py`, `tests/test_situation_v1.py`.
