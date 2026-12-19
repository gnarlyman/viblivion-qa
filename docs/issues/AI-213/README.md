# AI-213 · Compare a shield spell with the character’s current needs at contact

_Formerly H-407._

**Harness / QA Runner, build 135.** At `L5_terra_119` decision 235 a [hostile mud crab](approach.png) was 399 units away. The Protect option listed the school and duration. It omitted the earlier cost and how Alteration contributed to the current plan. Terra chose guarded melee and recovered from 99.39 to 113 HP. Save `t02093` confirms usage gains in Blade, Block, Light Armor and Restoration without a new rank.

Carry forward the menu cost only after observing a new timed shield from the chosen spell. On an eligible live offer, show the earlier cost and, where applicable, the remaining required minor ranks for that attribute and the saved progress estimate. A fresh cost and all normal safety checks are still required to cast. No automatic action.

Rebuilding the branch through `L5_terra_119_t01828` and replaying decision 235 recovers 13 magicka from [the earlier verified spell](../AI-201/README.md), Alteration at 58% and one required minor rank for Willpower. The new regression initially had no such context. Controls cover unrelated or missing spells, no new effect, incomplete telemetry, expired evidence, a different school and satisfied needs. The combat magic and practice suites passed 135 tests. This checks delivery of information only.

In `L5_terra_123` from the same starting checkpoint, decision 23 received that context and [cast Protect](cast.png). The live menu cost was 13, magicka changed from 88 to 75.106 and the active shield had magnitude 4 with 29.9167 s left. Decision 24 used guarded melee. A [dead crab](after.png) and unchanged 113 HP were observed. `t00187` (`7445b9ac321b`) confirms Alteration 8 to 9, Willpower gains 6 to 7, unchanged 9/10 majors and 39 gold. Different encounters on two branches do not establish a causal effect on HP or a success rate.
