# {ID}: 51 swings at a wisp 21 units away, none of them lands

**Domain:** AI Play / Fighting. Not a game bug. Found in the review of the planner's reports on 2026-12-28.

`batch1_neutral_089`, decisions 236 to 240: four fights, 37, 51, 33 and 51 swings, all `timeout`. Both wisps stayed at 198 of 198 health, neither was hostile, Veyra lost nothing. Distance 21 and 6, height difference 2 and 3, facing them. AI-865 (reach) was fixed before this session.

Possible: too close, so that the blow begins behind it. `duel.py` has no rule to step back from one it stands in, and none that ends a fight after so many blows without effect.

## Fixed in PR #160
A fight whose blows take nothing from the foe now ends as `no_hit`, and that foe is refused for a while afterwards. Live since `batch1_neutral_105`; not yet seen at work.

## Open
The two wisps `000C5403` and `000C5404` never had a running AI process in the recorded data. Whether that is a fault of the game is not known: it was not compared with Retail.
