# AI-152 · Learning a skill mix from a verified level-up

_Formerly H-346._

**Harness / QA Runner · fixed locally.** `L5_terra_56` weighed possible skill uses at decision 0. The comparison did not tell the pilot which combination had already worked for this character, despite a verified transition under [AI-120](../AI-120/README.md). By `t02007` it had spent 22 gold and gained no ranks.

`play/level_history.py` first runs the independent campaign audit. A passed transition is eligible only when the opening save, ready save and post-sleep save reconcile. Check the class and revision at the three save boundaries, ten majors, a single queued level, no spill into a second window, exact skill deltas, the corresponding attribute counters and actual base gains. Skip partially earned target attributes at the opening boundary rather than guessing which skills earned them. An adjacent failed transition disqualifies the source campaign. A clean unfinished campaign can supply its already verified transitions.

The [frozen example](../../../src/vibqa/play/walkthroughs/level_history.json) starts at `MQ02_terra_04_t00193` and uses `L5_terra_39_t00088` and `t00105`. Two earlier major gains plus Athletics 2, Heavy Armor 3, Blade 1 and Restoration 2 make ten. Intelligence 8 came from Alchemy 6, Conjuration 1 and Mysticism 1. Speed 15 came from Light Armor 11, Acrobatics 2 and Athletics 2. Endurance 8 came from Armorer 2, Block 3 and Heavy Armor 3. The [offer](../AI-120/offer.png) and [saved result](../../reports/main_quest/level_save.png) support +4, +5 and +4 respectively. One example cannot establish reliability or prescribe the next level.

`tests/test_play_level_history.py` exercises missing and inconsistent evidence, assistance, incompatible classes and builds and the absence of source IDs from model input. `L5_terra_62` pinned all three reference file digests at launch including `53bc663cba0a` for this example.
