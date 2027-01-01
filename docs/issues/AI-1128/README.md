**Classification:** AI Play Issue (live journal text). Pointed out by Team 1 while fixing AI-1126.

**Seen:** `vanilla_new_knight_036` (Mograsha), quest "Allies for Bruma". Skingrad had just promised its soldiers (stage 23). The journal as told to the planner still said "I closed the Oblivion Gate outside of Bravil. I should speak to the Count about sending..." (stage 43, done earlier).

**Cause:** `quest_log.Updates.entry` took the entry of the highest stage done. The parts of this quest can be done in any order (`Quest.branches`), so a higher stage is not a later one. `further_on` already made this difference, the live path did not.

**Fix:** for such quests the newest entry counts: first the stages seen live, newest first, then the order in the save. Other quests are unchanged.

**Evidence:** last save of `vanilla_new_knight_036`: the log's newest row is stage 23, the highest stage done is 43. Now told: "I spoke to the Count of Skingrad. He promised to send some of his best soldiers to help defend Bruma."

**Open:** not yet seen in a live career.
