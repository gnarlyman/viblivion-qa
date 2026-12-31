**AI Play Issue.** `vanilla_new_evil_018` died at 00:48:51 MST in Dunbarrow Cove. After one Red Sabre Skeleton that had cost about 300 health in two bouts (she has 181, healed in between), the plan's next step was "attack 07013DBE", 3,238 units away. Next to it stood another, and a third fighter with 342 health joined (070178BB). All three were on her at once: she dealt 159 and lost 343.

**Cause:** `prospects._foes` counts only who is hostile already and within 1,500 units of *her*. Nobody had noticed her, so the forecast said nothing, the option had no cost beside it, and `pilot._obvious` took the step without a question to the decision model.

**Idea (owner `play/prospects`):** the cost of an attack on someone who has not noticed her = the target and those near the *target* who would attack, at the pace of her own fights. Say it beside the attack (plan step too) and in the planner's view, and do not take such a step as "obvious".

**Measured** (130 sessions, 2,122 attacks, 177 of them on someone who had not noticed her): this count puts the deadly one at 2.0 times her health; 28 of the 177 come out above 1.2 times and only 1 of these was a death. So it is good for a warning and for asking, not for a ban.

Data scripts: `C:/Users/mschon/AppData/Local/Temp/sh/ahead.py`, `ahead2.py`. Not started: `prospects.py` is outside the present Track 3A scope.
