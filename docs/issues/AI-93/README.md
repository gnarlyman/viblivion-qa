# AI-93 · Barter could not browse past the first group of items

_Formerly H-287._

**Harness / QA Runner. Fixed locally.** In `L5_terra_18` decisions 95 through 101, Terra alternated between All items and Miscellaneous seven times while looking for hammers. The [first page](stuck.png) showed books. The observed menu at physical turn 392 included some offscreen items but stopped at Cloth. Selecting a known item could scroll to it. Browsing further was impossible without switching tabs.

[Menu projection](../../../src/vibqa/play/v3.py) now gives both sides of a barter the same explicit scroll controls as personal inventory. The marker must be visible and interactive. A scroll drags only that marker. Named purchases retain the [price, side and identity checks](../AI-89/README.md). [Two failing controls](../../../tests/test_play_menu_gear.py) ended at Cloth on the old projection. Both now pass, including the negative cases for a missing target and legacy senses.

On a separate copy of `L5_terra_18_t00381`, build 135, `L5_browse_01` reproduced the [initial view](before.png) and moved the scrollbar twice to show [the next section](after.png). Recorded turns 7, 9 and 11 show unchanged possessions and balances of 145 and 1,000. The second drag exposed an offer for 21 repair hammers at 19 each in the sampled data, still below the rows in the screenshot. This was a six-decision external control without a purchase or campaign credit. Sandbox removed.

On the earlier decision 96, a matched pair of Terra calls both selected All items. At decision 100 after further cycling, the original list led to All items again. Adding only the scroll choice led Terra to select Scroll down. Four offline calls across `pending_800406ff5f` and `ordered_dab138faaf` under field training probes, 15.8 seconds, cost unavailable. The tool opens up another option. It does not guarantee the driver will notice it.
