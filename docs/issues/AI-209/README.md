# AI-209 · Compare a repair service with the player's own upkeep

_Formerly H-403._

**Harness / QA Runner, build 135.** `L5_terra_116_t01799` to `t01831` and `L5_terra_119_t00439` to `t00454` both spent 14 gold at different smiths. Each fell from 70 to 56 gold, with Armorer usage still at 7.779. The [service menu](service.png) distinguished a paid repair from practice. The [confirmation](confirm.png) had only a price. Once in the shop, the model no longer saw its plan or the cost of the alternative.

When a needed minor skill is Armorer and an unenchanted equipped item has documented damage, show the tradeoff in the repair dialogue, service menu and supported confirmation. Include the last estimate of progress, current tools, possible earlier offer, Barter availability when displayed and remaining gold for a full repair. Leave the choice and all clicks to the driver. Withhold after changes pending a save or when the attribute is already satisfied.

The comparison initially failed for missing menu support. Tests cover spare tools, a prior price, pending changes, an unrelated purchase, personal repair, unrelated conversation and closing the gap. A live continuation from `L5_terra_116_t01799` received the comparison at `L5_terra_120` decision 5 and selected Barter.

Decisions 6–11 reduced a stack of 20 to one and accepted the [18 gold price](purchase.png). The earned saves `L5_terra_120_t00012` (`48fb1b4b096f`) and `t00037` (`540f7a068466`) confirm 70 to 52 gold and zero to one hammer. [After the inventory fix](../AI-210/README.md) Terra used it at the shop and earned a minor rank without spending its final major advance.
