# AI-728: Away from the gate she stood before, to one she had closed

**Type:** AI Play / Search. **Status:** fixed, and seen in `rt_shara_56`: she went straight to the gate of Skingrad and in. Found on 2026-12-26 in `rt_shara_55`.

**Seen:** Shara had to close the Oblivion Gate outside Skingrad for the quest "Allies for Bruma". She stood 100 m from it and searched for "Oblivion Gate". The first row was the gate of Bruma, which she had closed long ago. She took the map to Bruma, walked to the dead gate, tried to go in, repaired her gear there and planned the search for a Sigil Stone. Back in Skingrad it began again. It cost about two minutes.

**Causes:**

1. The search marks the gates that a quest is about, and shows them first. It did so only for gates from the map data, not for those in sight. So the right gate lost its mark when she came near it.
2. The search did not know which gates were closed. Four of the five that it put first were.

**Fix, for every character:**

- A gate in sight gets the mark too, and comes before those far away.
- The save tells which gates are closed: the script of each gate has a variable for it (`quest_spots.gate_ends`, `quest_log.snapshot`). A closed gate is left out of the search. When it stands before her, it comes last, with the note "closed for good: it leads nowhere", and no plan step leads to it.
- "Oblivion Gate near Skingrad" now counts gates in sight as well.

**Checked with real saves:** for `rt_shara_55` the save names five closed gates, the same five that her journal names. The first hit is now the gate of Skingrad.

**Tests:** `tests/test_play_planes.py::test_the_gate_of_her_quest_comes_first_in_sight_too_and_a_closed_one_not_at_all`, `::test_the_save_tells_which_gates_are_closed`.
