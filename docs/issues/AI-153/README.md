# AI-153 · Payments arriving during spoken dialogue

_Formerly H-347._

**Harness / QA Runner · fixed locally.** During the [farm hand-in](payment.png) the inventory first changed while Valus spoke. In `20261216_071458_2ed5`, logical turn 736 still showed 53 gold. Physical samples through turn 752 showed 203. `t00771` (`7f6164da7af5`) recorded quest completion. The [portrait hand-in](portrait.png) in `L5_terra_61` had the same problem. Logical turn 174 still showed 44 gold. Physical turn 190 showed 244 gold, two removed items and three additional stacks totalling eight gems. `t00215` (`14f5d2a86cdd`) confirmed completion and the balance.

`play/belongings.py` compares complete inventory snapshots at the start and end of the whole decision when a subsequent spoken line changes inventory within the same cell. `play/session.py` exposes the net result to the driver and the existing quiet-save policy. Preserve the original click and each physical sub-turn for investigation. A change in inventory alone confers no quest credit.

Before the change the two click results produced no progress event. Reprocessing the recorded samples yields `gold_received` and `inventory_exchange` respectively. `test_payment_during_spoken_reply_is_counted_once_and_requests_a_save` covers omission, ambiguous sampling, immediate payment and a later second change. No Retail difference claimed.

On build 135 the [live retest](retest.png) in `L5_terra_62` recorded 60 gold at the decision 217 click, then 260 at decision 218 with `during=dialogue`. The key and portrait left inventory. Three pearls, three flawless pearls and two topazes were added. The earned `t01314` (`a436fa54972c`) reported `inventory_exchange`. The independent save count was 260 gold. This confirms the sampling change. A separate driver audit gap prevents promotion from this trace.
