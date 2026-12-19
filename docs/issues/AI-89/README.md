# AI-89 · A short merchant list ignored a small scrollbar drag

_Formerly H-283._

**Harness / QA Runner. Fixed locally on build 135.** `L5_terra_14` found the right merchant and selected the same Repair Hammer row on decisions 53, 54 and 55. The [list](initial.png) had room for six rows. The next row was below the pane. Dragging the marker about 13 pixels left the item and the marker at the same coordinates. The driver left without a purchase, later returned to the same problem and checked the ownership of a loose hammer.

The [menu reader](../../../src/vibqa/play/v3.py) preserves the end of the merchant scroll track alongside the usual proportional drag for long lists. If the row position does not move after that drag, [selection](../../../src/vibqa/play/skills.py) can try the edge within its existing three-drag budget. The same pane, list index, item label, stats, trade side and balances must still match. Scrolling never confirms the quantity or price.

| Fixed inputs from `L5_terra_14_t00510` (`b54bb7630e`) | Result |
| --- | --- |
| `L5_buy_tool_01` | [Selection failed](control.png) with `outside_list` and 202 gold. |
| `L5_buy_tool_02` | [Item visible](visible.png) at 19 gold. [Quantity menu](quantity.png) opened at 43, with the same 202 gold. The offer correctly estimated 817 total and at most 10 affordable. |

Each isolated test used four decisions and stopped at the turn limit. No purchase or character gain is credited. Both sandboxes were removed. [Tests](../../../tests/test_play_menu_gear.py) failed on all four ignored-drag cases before the change and now cover both a successful selection and rejection of changed prices, balances and trade sides. The [original long-stock test](../AI-69/README.md) explains why dragging to the end on the first try would be unreliable.

### Autonomous purchase

On the same initial state `L5_terra_15` independently chose three, confirmed and [completed the purchase](bought.png). Physical turn 21 recorded +3 of `0000000C` and −57 of `0000000F`. The merchant stack dropped from 43 to 40. The next earned save `L5_terra_15_t00028` recorded 145 gold. This demonstrates a successful purchase on Viblivion. A single-click inventory probe cannot establish Retail parity for the entire transaction.
