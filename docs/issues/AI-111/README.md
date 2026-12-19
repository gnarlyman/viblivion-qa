# AI-111 · Large barter lists skipped stock between pages

_Formerly H-305._

**Harness / QA Runner & Scripts · fixed locally.** In `L5_terra_33`, decision 84, a single scroll at Falanu's shop jumped from antidotes to strong potions. A row under the first visible page could pass above the next page without a chance to select it. The allocated thumb size was a poor estimate of content travel.

![Last visible potion on the first page](before.png)
![Next page after one scroll](after.png)

`v3._inventory_scroll` measures list content displacement against thumb travel. `skills.menu_select` corrects toward a three-quarter page displacement on an overshoot. Correction requires the same list and side, measurable movement and a stable range. Real menu records at t0993 moved by 2,187 menu units, about 27 rows. Replaying the first drag against the measured offset yielded a reverse correction. Synthetic controls in `tests/test_play_menu_gear.py` cover loss of overlap, corrections and changed lists. The screenshots show the original gap.

A second problem was forgetting prices when leaving the shop. `consult supplies` now retrieves a bounded history of comparable per-item quotes from sellers, also shown for healing when returning to the speaker. Quotes are prior observations. Recheck the current price and stock. The `tests/test_play_belongings.py` controls exclude customer inventory and unattributed offers. Replaying `_33` recorded Felen's 159 gold healing quote and separate ordinary and strong quotes from Falanu at 167 and 264.

Live check on build 135 in `L5_terra_35`. Decision 139 scrolled twice in 83 frames. The [ordinary healing offer](offer.png) had 11 bottles at 167 each. After choosing one and confirming, the [seller showed ten](bought.png) and gold fell from 195 to 28. Save `L5_terra_35_t01913` confirmed 28 gold. `L5_terra_36` later used the same correction in a bookstore.
