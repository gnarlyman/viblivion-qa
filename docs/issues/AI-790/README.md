# AI-790: Wedged behind an open gate by a crowd, and only tried to run

**Type:** AI Play / Fleeing. **Status:** fixed (`9b6336da`, #74). The crowd is played, the rule for being held on the spot is covered by tests and recorded sessions. Found on 2026-12-26 in `batch1_neutral_030` (Veyra, frozen batch code), Talos Plaza Sewers, at [-1667, 1296, 364].

**Seen:** she stood between the wall and the open leaf of gate `00067591`. Two rats with 4 health each and three goblins stood within 170 units and filled the way out. For 169 seconds she walked against them, stepped aside, hopped, drank and tried to flee 60 times. She did not move a step. The session ended as stalled.

**Cause:** the forecast said that all five would cost 616 health, and she had 69. So both models chose to run, again and again. Nothing told them that running had not moved her at all.

**Fix, for every character and driver:**
- Three tries to get away that leave her on the same spot (40 units), with an enemy within 170 units, count as held. A walk that was refused, or that an enemy ended at once, does not count.
- Then the forecast is replaced by "Running is no choice now", with the weakest enemy in the way by name, ref and health.
- `rt-play` no longer offers moves that need walking, except a step aside. Other drivers get running refused.
- It is over as soon as she strikes or gets away. Enemies that cannot be killed do not count.

**Checked:** in 220 recorded sessions the rule would have fired in this one only, four times, first at turn 5344.

**Played:** `crowd_lab_1` and `_2`, from `batch1_neutral_030_t04759`, 9 minutes each. With the fixes since then (AI-779 to AI-797) she fought the same crowd at the door, one or two at a time, healed in between, killed 9 and 8, and went through that gate with full health. She was not wedged again, so the new rule itself has not been seen in play.

**Code:** `progress.py` (`_pin`, `hemmed`), `prospects.py` (`hemmed`, `annotate`), `session.py` (`_trapped_flight`), `rt_play/moves.py`. **Tests:** `tests/test_play_prospects.py`.
