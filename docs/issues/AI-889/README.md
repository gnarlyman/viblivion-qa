# {ID}: 51 swings at a wisp 21 units away, none of them lands

**Domain:** AI Play / Fighting. Not a game bug. Found in the review of the planner's reports on 2026-12-28.

`batch1_neutral_089`, decisions 236 to 240: four fights, 37, 51, 33 and 51 swings, all `timeout`. Both wisps stayed at 198 of 198 health, neither was hostile, Veyra lost nothing. Distance 21 and 6, height difference 2 and 3, facing them. AI-865 (reach) was fixed before this session.

Possible: too close, so that the blow begins behind it. `duel.py` has no rule to step back from one it stands in, and none that ends a fight after so many blows without effect.
