# AI-203 · Show equipped condition and verify personal repairs

_Formerly H-397._

**Harness / QA Runner, build 135.** In `L5_terra_113` the smith's menu at decision 6 showed a 5% shield, a 19% sword and 77% raiment. Decisions 60–61 inspected and declined a stack of twenty hammers. Two were already in the pack. The model could ask about supplies but lacked a consistent warning about the condition of equipped gear. Using a hammer can improve an item without consuming the tool or raising a rank, leaving no milestone.

Read explicit health on unambiguous worn single copies in the last earned save. Match the current equipped ID, record type and count against a complete inventory. Compare with the catalog maximum, keep three items at most and label percentages as historical. When an item is below half condition, show the hammer count and how to check the live menu outside immediate danger. Suppress stale values with a pending checkpoint. Consult supplies and the Armorer opportunity for details. A personal repair click queues an earned save when safe. The click alone proves nothing.

The same start `L5_terra_113_t01947` produced different choices. `L5_terra_115` went on to look for Rosentia. With the new information, `L5_terra_116` opened inventory at decision 1, closed and reopened it several times, then found a hammer and made five repairs across three visits. The later refinement keeps the context on inventory screens with the applicable visible tab or scroll action. No menu selection is automated.

| Earned save | SHA-256 prefix | Sword | Shield | Hammers | Armorer usage | Rank |
|---|---|---:|---:|---:|---:|---:|
| `113_t01947` | `b7f16a9dbaa6` | 19% | 5% | 2 | 0.28 | 13 |
| `116_t00025` | `0706979eb094` | 31% | 29% | 2 | 3.28 | 13 |
| `116_t00036` | `8679335aff9b` | 31% | 53% | 1 | 4.78 | 13 |
| `116_t00135` | `87b1b8d86691` | 56% | 53% | 0 | 7.78 | 13 |

[Before](before.png) and [after](after.png) show the matching condition and hammer counts. Estimated progress went from 3% to 85%. No new Endurance credit yet. This is evidence of use in one pilot, not a consistency result.

Regression cases exercise missing or ambiguous copies, stale equipment, incomplete inventory, personal versus paid repair, invalid or failed clicks, thresholds, combat and missing menu guidance. The new inventory case first failed with an absent `maintenance` field.
