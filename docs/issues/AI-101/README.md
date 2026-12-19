# AI-101 · Skill-book gains lacked an isolated replay and control

_Formerly H-295._

**Harness / QA Runner. Fixed locally.** The book may open and finish fading between samples. In `L5_terra_27`, turn 44 showed the activation and transition but only a quicksave notice. The rank notice arrived at turn 49. The sampler now requests an earned checkpoint on a new skill book interaction, handles the fade and measures what changed.

### Independent sources

The [discovery pass](../../../src/vibqa/play/discovery.py) audited `L5_terra_27_t00042` (`3ff2cfecbc6d`) and `t00046` (`356a0bf543db`). The same targeted copy had no crime warning, a delivered activation and only a neutral wait before F5. Armorer rose from 12 to 13 and Endurance credit rose from four to five. No other rank changed. The observations never showed the Exit click. Discovery rejected this run on its own.

The same build's `L5_terra_21` had an observed book page at turn 207 and a single linked Exit click at 208. It lacked a suitable starting checkpoint. Only the closing inputs were reused, after matching executable, capture size, source cell, placed reference, base, title and actual click coordinates. Both sources are recorded. This adds no independent campaign repetition. [Failing controls](../../../tests/test_play_discovery.py) include a different executable, changed copy, incorrect cursor, intervening input, wrong menu choice and a missing or unrelated rank increase.

### Retail verification

[Permanent scenario](../../../scenarios/scripts/s_probe_skill_book_00060902_00030425.txt) uses the [earned fixture](../../../scenarios/fixtures/3ff2cfecbc6dc7571c4c0a237d250303e22cf86ca389ae6f81ff810c3d6e7686.ess). Private investigation `035ea72ddb90442d9974ac332a0680a3` used build 135 (`5a9f1a04`) and pinned the same four Retail captures for build 151 (`30628bd6`). Run numbers below are local to the investigation.

| Action | Retail | Build 135 | Build 151 | Saved Armorer |
| --- | --- | --- | --- | --- |
| Read and exit | [R4](retail.png), R1 | [V6](build135.png), V7 | [V11](build151.png), V10 | 12 to 13 |
| Omit both inputs | R3, R2 | V8, V5 | V9, V12 | 12 to 12 |

All twelve fresh saves had unchanged player book counts, unchanged level and no other rank changes. The eight comparisons passed. Effective HDR on, Bloom off and multisampling 0 in all twelve renderer reports. All eight port runs were headless. Both batches finished with no running rows. No functional game discrepancy. [Replay controls](../../../tests/test_probe_book.py) and [comparison controls](../../../tests/test_probe_compare.py) exercise missing or contradictory evidence.

An earlier exploratory combination of `_24` and `_21` was excluded from promotion. Its stdin-based comparison worker could not spawn on Windows. All eight captures finished, and comparison of the archived pairs agreed. The official investigation above ran independently through the CLI.
