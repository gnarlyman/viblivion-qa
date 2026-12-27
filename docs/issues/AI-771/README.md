# AI-771: Ran deeper into a fort, hurt and with two mages behind her, and died

**Type:** AI Play / rt-play planning. **Status:** the wrong hurry is fixed in code and tests, not yet seen in a run. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found on 2026-12-26 in `batch1_knight_003`.

**Seen:** Urzara (level 2) lost 96 health in one fight in Fort Blueblood and fled from two Marauder Battlemages. They had 12 and 14 health left. At 54 of 147 health she ran on towards the quest target, "with no stop for a fight". On the way four more joined, she drank three potions, and after 42 seconds she had 10 health and died.

**Cause:** AI-683 lets her run past enemies when the journal has just sent her to a place ("The Great Gate has opened! I must enter it at once."). The check also looked at the title of the entry. Any news about the quest "Leyawiin Recommendation" therefore counted as an order to hurry there.

**Fix, for every character:** Only the words of the entry count, not its title (`RtPilot._sent_on`).

**Also seen in** `batch1_neutral_011`: Veyra died in the same fort. Her plan was to leave, and the wrong hurry sent her on. The characters of the first batch play with code from before this fix.

**Open:** she fled from two enemies who were nearly dead. The planner saw that and said so, but its plan came after she had run off.

**Tests:** `tests/test_rt_play_life.py`.
