# AI-174 · Distinguish required minor ranks and explain an empty lesson budget

_Formerly H-368._

**Harness / QA Runner · fixed locally.** `L5_terra_89`, build 135. At `t00970` (`7cbb03e29648`) the level 2 Crusader had seven major gains and credits of 8 for Speed, 6 for Endurance and 3 for Willpower. The compact status showed four required minor gains in total. Even if all three remaining major gains went to Willpower, two ranks there would have to come from Alteration. That detail was only available on request.

The checkpoint summary and the plan comparison now share one calculation. For each attribute, allocate all remaining major gains except those required elsewhere. Limit them by skill capacity and report any unavoidable minor gains. Those are lower bounds within the shared total. The tests also cover two gaps where either could use every major rank and neither has a specific minimum.

A second ambiguity at decisions 38 and 117 was `no_match` for a lesson. The training query now distinguishes lack of a provider from a budget shortfall. Keep unaffordable leads out of the offers. Include the cheapest estimated shortfall, using a previous healing quote only when the player needs a replacement. The quote can be stale. Require an unambiguous balance and an eligible live or mapped provider. Never assume permission, current prices or a remaining lesson.

`L5_terra_92` resumed `L5_terra_87_t00119` (`1b87c6bfa266`) in Bravil with six major gains. Decision 0 saw a total minor minimum of four including at least one Willpower gain. The lesson check at decision 1 gave 130 gold, a previous healing quote of 159 and an estimated lesson of 60. The observed gap was 89. At decision 2 the pilot consulted local work. A new decision does not prove that the query improved earnings. The controls in `test_play_advancement.py` and `test_play_opportunities.py` previously failed on the missing floor and missing shortfall.
