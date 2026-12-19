# AI-88 · Frozen lookups triggered movement recovery

_Formerly H-282._

**Harness / QA Runner. Fixed locally.** On build 135, `L5_terra_13` stopped at decision 9 after nine consultations and one survey. Every observation had the [same frame](initial.png) and world frame 14. The automatic recovery `20261216_015208_5767` gathered flax, then eventually stopped in the same way. Its last nine queries after closing the map all had world frame 2181. Neither stop demonstrates failed movement.

[Progress tracking](../../../src/vibqa/play/progress.py) now separates consultations and surveys that consumed zero game frames from physical attempts. The model sees a count after four consecutive lookups. Sixteen consecutive lookups still cause a stop. The repeated-action detector can stop identical reads sooner. A search between failed walks cannot erase the movement history. Menu and other physical actions still count.

Replaying the recorded observations through the updated detector produced zero stops on both histories. This checks the classifier only. The two original failures and one recovery still count. [Regression controls](../../../tests/test_play_progress.py) cover planning, repeated questions, the hard limit and interleaved physical failure.
