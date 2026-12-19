# AI-189 · Distinguish the buyer's empty category from carried goods

_Formerly H-383._

**Harness / QA Runner · fixed locally.** On build 135 in `L5_terra_108` Terra tried to fund healing at Silverhome on the Water. It opened the [empty Apparel tab](apparel.png) multiple times while asking which goods could be sold. The [Misc tab](misc.png) had the same problem. The [inventory lookup](../AI-185/README.md) describes carried goods for comparison across buyers. Only the live barter screen shows the current offers.

The existing empty-category notice handled the merchant's stock. It now handles the selling side too. Require the selected tab, the correct switch, a barter balance and no item or scrolling controls. Match the displayed Apparel and Misc headers with their corresponding controls. Leave the normal menu intact. Never conclude the player owns nothing in that category or permanently blacklist a merchant.

Replayed the raw observations provided to Terra. Decision 82 had [offers on screen](offers.png) and no notice. Decisions 84 and 89 now carry the sale-side notice. These were controls on archived observations. A change in actual repeated visits requires further pilot evidence. `test_play_commerce.py` initially failed all three sale-category cases and now checks wrong sides, missing balance, a non-shop menu, visible stock, ambiguous headings and scrolling.
