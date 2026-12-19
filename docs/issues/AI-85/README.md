# AI-85 · Attempts to gather ingredients disappeared between decisions

_Formerly H-278._

**Harness / QA Runner. Fixed locally.** In `L5_terra_11` Terra consulted alchemy at decision 19. The suggested nearest harvest for Restore Health was the mushroom it had just tried. It initially chose another plant, then tried the first one again. A successful input can have no yield. The HUD can still show an old notice.

| Physical turn | Reference | Fresh result | Change to `0006251E` |
| --- | --- | --- | ---: |
| 613 | `000377DC` | [Explicit failure](empty.png) | 0 |
| 619 | `000377D8` | No fresh line | 0 |
| 623 | `000377DA` | [Cairn Bolete Cap](cap.png) | +1 |
| 626 | `000377DC` | [No fresh line](again.png) | 0 |

[Attempt history](../../../src/vibqa/play/progress.py) checks the public and raw references, plant type, delivered activation, gameplay and advancing frames. The last 24 attempts are advisory. [Ingredient search](../../../src/vibqa/play/belongings.py) prefers another loaded plant of the same yield when one exists. Previously tried plants remain searchable. A new positive inventory delta for the expected ingredient can request a quiet field training save. Missing evidence gives no credit. A stale HUD line alone cannot classify a failure.

Replayed the verified ancestry of `L5_terra_11_t00584` and `L5_terra_11_t00647`. Both had two earlier attempts from the parent chain. Only the second had the four cave attempts shown above. Replaying physical results requested a save at 623 only. The live process predated this change. No new gameplay is credited for the replay.

[Save boundary and input controls](../../../tests/test_play_clean_nodes.py), [alternate plants and retry controls](../../../tests/test_play_magic.py) and [fresh notice and inventory controls](../../../tests/test_play_belongings.py) exercise the change.

On build 135, `20261216_015208_5767` physical turn 37 [harvested flax](flax.png), gained one `000A7927` and saved at `t00038`. Each of the next three mushroom activations (140, 143, 146) produced “You find nothing of use.” Inventory still held only one ingredient. No new ingredient save followed those attempts.
