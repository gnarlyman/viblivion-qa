# AI-164 · Replay a paid lesson and verify both sides of the transaction

_Formerly H-358._

**Harness / QA Runner and Comparator · fixed locally.** A dialogue-only check could not detect a charge without training or a free lesson. `L5_terra_68` showed both the price and the steady-state effect but lacked a second approach save for that trainer. The independent continuation `L5_terra_76` approached the trainer again. The [price check](source.png) and purchase are between `t00024` (`9397986b69b8`) and `t00043` (`f64a5c4e45fa`).

Discovery requires a stable aimed speaker, confirmed dialogue and one training purchase at the displayed price. It preserves the cursor adjustment and three or five delivered clicks, including an optional initial check of the price. Require an isolated fresh save with the same class and level, exactly the observed skill gain, the expected gold change and no other inventory count changes. Omission requires unchanged skills and counts. The menu reports 0/5 before purchase. The saved training quota is outside this assertion.

Registered [s_probe_training_0002f759_0002d155_block_140](../../../scenarios/scripts/s_probe_training_0002f759_0002d155_block_140.txt) through investigation `75c6023367244ba0b392db551b258135`. Independently reopened all twelve result saves. Retail 4/3, build 135 runs 5/7 and build 151 runs 10/11 show Block 14 → 15 and 238 → 98 gold. Retail 2/1, build 135 runs 6/8 and build 151 runs 9/12 preserve 14 and 238. The second build used the same Retail references. Both comparisons reported similarity differences. The tested outcomes match.

[Retail](retail.png) · [135](build135.png) · [151](build151.png) · [151 omission](omit.png). Screenshots at frame 1882, just before the recorded purchase. Tests in `test_play_lesson.py` and the probe tests reject wrong prices, extra rank or inventory changes, omitted clicks and inconsistent saved evidence.
