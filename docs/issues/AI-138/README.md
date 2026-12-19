# AI-138 · An opening greeting could pay without a receipt or checkpoint

_Formerly H-332._

**Harness / QA Runner · fixed locally** in `progress.py`, `belongings.py` and `session.py`. Build 135, `field_training`. `L5_terra_48` decision 10, [t111](greeting.png) changed the live gold stack from 54 to 104. The last step shown to the driver was Activate, without a transfer. At decisions 19 and 38 it was still asking for the advance. The eventual `_48_t00338` save verifies payment in the journal.

The driver now receives the before/after difference from complete inventory on a delivered activation of the same live NPC opening the dialogue menu. A brief reminder survives listening. A positive observed balance change requests a checkpoint after normal safety checks. Neither dialogue text nor a change in gold alone completes a quest.

`L5_terra_50` from `L5_terra_48_t00109` (`66e1e20c96a1`) activated Reynald immediately. The model saw a +50 change, 104 balance and pending `gold_received`. The [quiet checkpoint](save.png) at `_50_t00030` (`ee4100ce5c53`) confirms 104 and the first Separated at Birth entry recording payment. `tests/test_play_repeat_greetings.py` includes Listen, no delivery, another menu, incomplete inventory, unchanged gold and expiry.
