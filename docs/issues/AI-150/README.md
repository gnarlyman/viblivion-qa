# AI-150 · Comparing work against a healing shortfall

_Formerly H-344._

**Harness / QA Runner · fixed locally** in `play/opportunities.py` and `walkthroughs/jobs.json`. From `L5_terra_54_t00307`, `L5_terra_56` decision 3 had no healing potions and was 55 gold short of the previous quote. The search returned two dangerous assignments and one investigation. Neither the comparison across towns nor the five potentially useful skills on one assignment answered how to fund supplies before a fight.

Job cards can record an early payment available without mandatory combat. While comparing plans or browsing work in an area, show at most one such offer if it could cover a confirmed shortfall and the quest is absent from a readable journal. Carry through its risks and conditions. Exclude existing, completed, pending and ambiguous quests. No payment, skill rank or permission is inferred from a card. `test_early_income_can_outweigh_skill_count_when_a_healing_quote_is_unaffordable` failed before the change. Forty focused tests pass.

`L5_terra_60` decision 1 from the same checkpoint received the 55-gold gap, a possible first payment of 150 gold and a Sneak opportunity in Skingrad. Terra initially chose to check a guild contact. This proves delivery only.

Terra then travelled to Skingrad, accepted the assignment, sighted Bernadette at dawn, returned and [received 150 gold](first_report.png). `L5_terra_60_t01238` (`5b6170f43e5d`) confirmed 104 → 254 gold, no potion yet, and the second assignment. The observation gained no Sneak usage. Terra had crouched, performed a zero-time survey and stood up without moving.
