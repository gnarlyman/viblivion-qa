**Harness / QA issue (AI play).** Fort Bulwark, lower hall (`01001432`), "Wisdom of the Ages". Incidents #308 and #320 (`batch1_good_200`); the same place stopped `batch1_knight_187` and `batch1_neutral_183`. Follows AI-967 and AI-1010.

The dart area `0100155E` takes about 1.1 health a frame. In it hangs Turn Handle `0100155F`, which lowers Drawbridge `0100144A`, the only way on. Elara (487 health) came to the fort in three sessions and never pulled it. Four faults:

1. **The second bridge was not asked for.** A trip looks for a shut gate on its way when it sets out. After it had opened the first bridge it walked on without asking again, and ran off the edge at the second (`batch1_good_200` t35001, no damage up to there).
2. **She turned back too early.** A walk ends when a trip has cost 30 % of her health. She stopped 175 units before the handle with 273 health (t35076); about 40 health of the way was left, and the way out cost more.
3. **The way out led over the raised bridge** (t35078-35091, t35597): `traps._way` followed the paths without asking which gates are shut. She fell into the hall below, twice.
4. **She would have waited ten seconds for the bridge in the middle of the darts** (about 600 health).

**Fix**
- `traps` measures what the area takes in a frame, and compares it with the way that is left, the use of the handle and the way out again. She goes on when she can pay for that, or when it is the shorter way out.
- What can still be used under the crosshair is used before she leaves.
- After the handle she leaves the area first and waits outside.
- The way out leads through no shut gate, nor over a bridge that is still coming down (`levers.coming_down`).
- A trip asks for the next shut gate after it has opened one.
- No separate trap warning stops her while the area is firing at her already.

**Lab `lab_dart2`** (build 407, node `batch1_good_200_t35331`, uncommitted code of the fix): one single `travel` to `0100143F` pulled the handle, left the area, waited outside, crossed the bridge and went on until an enemy came, 920 units from the goal, with 487 health at the end.
