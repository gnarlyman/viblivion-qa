# AI-165 · Check connected entrances when a city route has no walkable start

_Formerly H-359._

**Harness / QA Runner · fixed locally.** Build 135, field training. [Live traversal and query refinement](../AI-170/README.md) confirmed in `L5_terra_88` and a replay of `L5_terra_86`.

Selecting the correct gate did not put Terra on its approach. In `L5_terra_72` the target was `00007DE3` at decision 32. Between decisions 31 and 55 (turns 311 and 579) four replans over 483 frames returned within 0.01 horizontal units. At decision 93 the goal was still 8,897 units away. [Railing](rail.png).

A wider search for a starting vertex failed the live control. In `L5_terra_77` the heading at decision 4 agreed with vertex 292 (184.28 degrees), but [a wall](wall.png) stopped the approach 571 units short. The 900-unit shortcut was removed.

Where there is no anchored direct route, the survey can now check up to three nearby doors with two distinct reciprocal exits each. It requires a connected path through the interior and onward to the exterior target. It preserves the first destination across refreshes. In cached states near County Hall and the courtyard (`L5_terra_72_t00884` and `L5_terra_77`), the alternative leads through `000277F8`, `0002B612` and `0002B629` toward `00007DE3`. Those IDs appear only in the evidence.

`L5_terra_79` and `80` failed after 5 and 3 decisions on missing cell fields, then `81` failed after 20 on an unnamed path result. The survey skips incomplete destinations. `tests/test_play_world.py` covers the positive case, same-exit loops, broken or one-way links, existing direct paths, and incomplete or actor results. Route selection alone cannot establish passage through a door.

`L5_terra_82` was still running the older code. It stopped at a `path` query after 364 decisions, also on a missing name. Replayed its last observation and earned ancestry on the current atlas. The same query returned eight paths. The potion merchant and lodge queries also returned eight hits each.
