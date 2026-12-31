**Classification:** AI Play Issue (`rt_play` commitment, Team 1).

**Seen:** `vanilla_new_knight_036`, raw incident #408. Seven planner reports from turn 499 to 621: the expedition lists doors of Castle Skingrad as untried ways while the character stands in Kvatch.

**What the record shows** (`situation/commitment.jsonl`, `situation/suspected_issues.jsonl`)
- The expedition of "Allies for Bruma" stayed on Castle Skingrad after Skingrad had pledged its aid and the character had gone on to Kvatch.
- At turn 665 it was on "Fighters Guild" (phase `dungeon`), still with the milestone "I closed the Oblivion Gate outside of Bravil. I should speak to the Count about sending".

**Likely cause (not proven):** the expedition is tied to the quest title. This quest has several places at once, so finishing one of them does not end the expedition.

**Harm:** the planner is told of doors in another county. It noticed that itself and reported it; no wrong walk because of it has been shown.

**Open:** cause to be confirmed and fixed in `rt_play/commitment.py` / `pilot.py`.
