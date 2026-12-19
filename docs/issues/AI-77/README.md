# AI-77 · A quantity dialog lost the offer between decisions

_Formerly H-269._

**Harness / QA Runner. Fixed locally.** Build 135, field training, December 16, 2026.

Verified autonomously in `L5_terra_10`. After a [60 gold lesson](lesson.png) the model [selected one](one.png) of three bottles. The confirmed offer at turn 45 yielded [183 gold](purchase.png) and one additional Potion of Healing. The first quiet checkpoint `L5_terra_10_t00052` (`5cd62e0db14f`) recorded the exchange and verified Alchemy 6 → 7. See the [campaign log](../../reports/main_quest/README.md) for the separate level objective.

Terra selected a stack of three Potions of Healing costing 159 gold each. It had 402 gold. On turn 140 of `L5_terra_09` it saw only the number 3, “How Many?”, Ok and Cancel. The [player display](quantity.png) also showed the warning about insufficient gold. The preceding row and its cost were absent from the next model input. The stack was selected twelve times from turn 108 to 158 without a purchase. [AI-69](../AI-69/README.md) had already made the slider usable.

[Trade feedback](../../../src/vibqa/play/belongings.py) binds the selected row to a confirmed barter click. The displayed count drives a fresh estimate, including how many the player can afford. The game still quotes the final price. Leaving the dialog clears the estimate. The driver chooses the count and authorizes the transaction. A signed inventory delta schedules one quiet checkpoint for field training. The same mechanism covers payment for a service or putting on new gear. A click without an observed change earns no checkpoint.

Offline replay of the archived inputs showed 477 gold and a maximum of two in all twelve cases. On the separate operator control `L5_trade_09`, the readback changed from 3 for 483 gold to 1 for 161 gold. Only turn 61 showed [payment](payment.png) and the extra bottle. It does not count as an autonomous purchase. [Controls](../../../tests/test_play_belongings.py) include stale selection, an unseen count, a failed click, sales, non-barter transfers and missing deltas. [Checkpoint tests](../../../tests/test_play_checkpoints.py) verify deferral through menus and a single save after dialogue.
