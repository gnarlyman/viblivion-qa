# AI-196 · Equipment at the point of sale

_Formerly H-390._

**Harness / QA Runner. Build 135, field training, Terra.** Before this change, the [sale list](list.png) and [confirmation](confirm.png) exposed the item and price without the player's equipment state. `L5_terra_111` decisions 47–48 sold the only equipped Steel Shortsword (`00047ABF`) for two gold. Verified `t00421` (`44b345017781`) to `t00444` (`e6a05a3172fa`) went from six to eight gold and lost the sword.

`commerce.annotate_sale` matches the player's gear to the selling pane and a direct Sell confirmation. It marks worn items and warns when the sale would leave the player unarmed. Uncertain matches stay uncertain. Merchant stock does not count as player gear. The driver remains free to sell. Replaying the original observation now flags the sword at both decisions. The Copper Ruby Ring in `L5_terra_112` and the spare cuirass in `109` are unequipped controls.

From the same pre-sale save, `L5_terra_113` received the warning on decision 6, [sold the spare cuirass](armor.png) and greaves for 28 and 14 gold and [kept the sword](paid.png). `t00030` (`291a42129f01`) confirms 48 gold and one fewer each of `0001C6D1` and `0001C6D0`. One development retry demonstrates the choice is possible. It cannot establish a success rate.
