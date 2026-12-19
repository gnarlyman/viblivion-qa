# AI-168 · Check the character’s training record alongside the skill and gold

_Formerly H-362._

**Harness / QA Comparator · fixed locally.** The [paid lesson](../AI-164/README.md) asserted a rank and a payment but could still pass with a wrong general record. The first failing control in `test_probe_training.py` incremented the saved Training Sessions field a second time. The existing evaluator accepted it.

The [scenario](../../../scenarios/scripts/s_probe_training_0002f759_0002d155_block_140.txt) now reads Training Sessions and Skill Increases from each verified save alongside the class, level, ranks and item counts. Each counter must advance by one on payment and stay unchanged on omission. Missing or malformed values cannot verify a lesson. This does not infer the remaining quota for the current level from a lifetime count.

Reopened the original twelve saves under `75c6023367244ba0b392db551b258135`, verified seed and result digests against the manifests, recomputed progression and inventory, then applied the revised evidence check in memory. No new game runs or edits to the archive.

| Outcome | Retail | Build 135 | Build 151 | Gold | Block | Training Sessions | Skill Increases |
|---|---|---|---|---:|---:|---:|---:|
| Purchase | 3, 4 | 5, 7 | 10, 11 | 98 | 15 | 5 | 43 |
| Omission | 1, 2 | 6, 8 | 9, 12 | 238 | 14 | 4 | 42 |

All twelve matched. Adding one to Training Sessions in each in-memory result made all twelve fail. [Price](../AI-164/source.png), [Retail](../AI-164/retail.png), [build 135](../AI-164/build135.png) and [build 151](../AI-164/build151.png).
