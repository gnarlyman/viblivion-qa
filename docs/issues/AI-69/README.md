# AI-69 · Buying a single potion from a long list

_Formerly H-260._

**Harness / QA Runner. Fixed locally on build 135.**

In `L5_trade_03` Eilonwy sold three Potions of Healing for 161 gold each. The driver had 202 gold. The sampled list extended [behind the tabs](initial.png). The ordinary encumbrance footer was absent. An off-pane item could therefore be clicked as if it were on screen. The quantity dialog defaulted to [all three](stack.png), and the driver had no way to reduce it.

[Menu observations](../../../src/vibqa/play/v3.py) distinguish the two gold balances. [Selection](../../../src/vibqa/play/skills.py) scrolls toward the requested row and checks its identity, side, stats and balances again. Changing tabs alone left the same row clipped in `L5_trade_04`. Dragging all the way to the end skipped the row in `L5_trade_05`. Both aborted without spending gold. `L5_trade_06` used the scrollbar proportions to bring the row into view. The `set_quantity` action adjusts the slider and reads back the count. The model must still confirm the quantity and the price separately.

* `L5_trade_07` reduced the displayed count to one. `L5_trade_08` confirmed the count and reached the [161 gold offer](offer.png). Gold remained at 202.
* `L5_trade_09` confirmed Yes. Turn 61 showed gold falling from 202 to 41 and the player's stack of `00098496` rising from two to three. The [merchant's stack](paid.png) fell to two. Turn 63 independently read the player's supply counts.
* These were fixed inputs from `MG_join_02_t00101`. The campaign earned no credit or supplies. [Menu tests](../../../tests/test_play_menu_gear.py) check off-pane rows and missing balances. [Slider tests](../../../tests/test_play_bed.py) include a changed menu, invalid quantities and no automatic confirmation.
