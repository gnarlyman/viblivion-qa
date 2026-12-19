# Tutorial checkpoint investigations, 15 December 2026

**Seven of ten distinct interactions reproduced on Retail and both Viblivion builds.** Four became regular sweep scenarios. Two other encounters showed repeatable differences in the target's life state. One recorded outcome could not be reproduced on either engine.

The [investigator](../../AI_PLAY_INVESTIGATION.md) screened 22 recorded tutorial attempts. Six failed the history audit, seven had no qualifying interaction, and nine supplied 21 eligible traces. Five were door transitions covered by the earlier work. The other 16 comprised eight inventory transfers, four conversations and four fights. Grouping by effect left three inventory cases, three dialogue cases and four fights. Each distinct case was tested from one checkpoint.

The operator chose interaction categories and narrowed the input sessions to surface additional candidates. Each invocation chose the highest-ranked unregistered case in its pool. The program extracted the target, checkpoint, actions and expected result directly from play records. No quest markers, new model requests or hand-authored input routes were needed.

## Permanent scenarios

All four scenarios reproduced the intended effect in both positive trials on Retail, build 135 (`5a9f1a0`) and build 151 (`30628bd`). All six omission trials per case lacked that effect. A separate ordinary build 151 sweep then passed all four interaction checks with fresh Retail captures. Its broader scores are below. Select a run ID to see its capture sheet.

| Scenario and checkpoint | Measured result | Retail | Build 151 | Overall comparison | Visual / state |
| --- | --- | --- | --- | --- | --- |
| [Use Baurus' Key](../../../scenarios/scripts/s_probe_inventory_0002282e_00022282_a6650ddc5c.txt) `NG_nav_full_02_t03009` | One fewer `0001E702` | [R#9442](run_9442_sheet.png) | [V#9444](run_9444_sheet.png) | CLEAN_MATCH | 99.98% / 100% |
| [Take All from Captain Renault](../../../scenarios/scripts/s_probe_inventory_00032a15_0001fbb9_4c500a62e5.txt) `NG_v3_03_t00321` | One more each of `0002CF9F` and `00047ABF` | [R#9440](run_9440_sheet.png) | [V#9446](run_9446_sheet.png) | CLEAN_MATCH | 99.96% / 100% |
| [Speak to Baurus in prison](../../../scenarios/scripts/s_probe_dialogue_00032a17_0001fbb9.txt) `NG_crumb_03_t00580` | Opens dialogue showing Baurus | [R#9441](run_9441_sheet.png) | [V#9447](run_9447_sheet.png) | NEAR_MATCH | 99.21% / 100% |
| [Rat encounter](../../../scenarios/scripts/s_probe_combat_00038176_00022ff6.txt) `NG_full_03_t00629` | `00038176` enters a dying or dead state | [R#9443](run_9443_sheet.png) | [V#9445](run_9445_sheet.png) | DIVERGED | 73.72% / 75% |

The last scenario checks a specific actor's life state. The pre- and post-action saves establish that result independently of the screenshot score. In the private trials the actor was dying (life state 1) in all six positive saves. The overall comparison still diverged on both builds in both repeats. Matching the interaction leaves differences in movement and appearance open for investigation.

```powershell
.\.venv\Scripts\python.exe -m vibqa.cli sweep --build-id 151 --shim --weather-sync --scenarios s_probe_inventory_0002282e_00022282_a6650ddc5c,s_probe_inventory_00032a15_0001fbb9_4c500a62e5,s_probe_dialogue_00032a17_0001fbb9,s_probe_combat_00038176_00022ff6
```

## Additional interactions

Three further cases verified on all three engines or builds. They ran without `--promote` to test whether the same detector worked across different contents, places and speakers. The IDs below belong to each private investigation.

| Checkpoint | Observation | Retail | Build 151 |
| --- | --- | --- | --- |
| `NG_nav_full_02_t00363` | Take All from the same actor also transferred `00066C44`. The check required all three deltas. | [R1](transfer-1.png) | [V12](transfer-12.png) |
| `NG_full_03_t01977` | Baurus in the Sanctum showed different dialogue from the prison case. | [R2](baurus-retail.png) | [V9](baurus-vib.png) |
| `NG_v3_02_t02184` | Both engines showed Emperor Uriel Septim in all three post-input captures per trial. | [R3](emperor-retail.png) | [V10](emperor-vib.png) |

The Emperor's background differs. The repeated positive pairs scored 46.81% visual and 50% state similarity on both builds. Both Sanctum conversations start inside the cell, so they do not resolve the earlier [door arrival difference](../../issues/G-122/README.md). The speaker check verifies entry into dialogue, without testing the exact line or a response choice. [AI-35](../../issues/AI-35/README.md) covers an unrelated tutorial notification that initially caused a false rejection in a prison control.

## Combat differences and controls

The investigator kept approach and aim inputs in both conditions, removing attack button events for the omissions. Every omission left its target alive. The following cases stayed outside the registry.

| Checkpoint | Actor | Retail with attacks | Build 135 with attacks | Build 151 with attacks |
| --- | --- | --- | --- | --- |
| `NG_v4_03_t00847` | `00159838` | Alive twice | Dead twice | Dead twice |
| `NG_crumb_02_t00891` | `00038818` | Dying twice | Alive twice | Alive twice |
| `NG_crumb_03_t01397` | `00159832` | Alive twice | Alive twice | Skipped after shared failure |

[**G-123**](../../issues/G-123/README.md) includes the two disagreeing pairs, screenshots, timelines, player positions and actor records. The players' paths separated during replay. Both encounters are now low-priority observations. Different trajectories leave contact unverified, and neither case shows a broken rule or blocked progress. The [functional review](../../issues/G-123/functional_review.json) preserves both decisions alongside the original comparison scores. The third case failed to reproduce the original death on either side and gives no evidence of a port difference.

## Functional review

The [updated investigation rules](../../AI_PLAY_INVESTIGATION.md#functional-parity) were applied to these ten cases and the two earlier door cases. The original `repeatable_difference` labels and `STATE/SYSTEM FAILURE` verdicts in the archived JSON describe the earlier comparator. [AI-36](../../issues/AI-36/README.md) records the corrected classification. All seven verified effects here and both door effects retained their results. Both G-123 encounters moved behind the remaining candidates in a discovery-only check for builds 135 and 151.

## Timing recheck

The [frame alignment fix](../../issues/H-225/README.md) was checked against all 116 original captures here plus 24 from the two door investigations. Every interaction outcome held. The figures in this report retain the original sweep IDs and scores.

## Evidence and limits

[Extracted trial data](evidence.json) lists every eligible trace and exclusion, checkpoint hashes, private investigation IDs, measurements, paired run IDs in Retail / Viblivion order and the shared results. The ten final investigations used 116 distinct game captures. The second build reused each case's four pinned Retail captures. All runs used the QA sandboxes, HDR on, Bloom off and multisampling zero. The port ran headless at 60 Hz. Raw reports live under `<artifacts_root>\ai_investigations\<id>`. The shared sweep is `registered.json` in `a0a456f14b104597bf15508d986960fa`.

For `00159838` a comparison worker failed to start from stdin on the second build. The comparator was run directly on the completed captures and pinned Retail pairs, producing `recompared.json`. The final assessment was rerun against the stored evidence for all ten cases. The sweep covered the four new registered scenarios only. These results describe the selected checkpoints and cannot estimate the frequency of failures across a full playthrough.
