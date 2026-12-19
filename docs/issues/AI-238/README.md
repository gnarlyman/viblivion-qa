# AI-238 · Allow the sleep transition to finish before replaying level-up choices

_Formerly H-432._

**Harness / QA Runner.** The learned input for the Leyawiin bed at `0003904E` started with the earned `L5_terra_128_t00116` (`28129fe083c7`). The later `t00132` (`e03d4f54a7ae`) showed level 3 and the chosen gains. IDs below are local to each investigation under `ai_investigations`.

Trial `32374ed7482641768763a9b05c339f5b` was inconclusive. Retail R4 and R2 were still loading when the first attribute movement started. Both input logs put the events scheduled for frames 1105, 1106, 1109 and 1112 together at 1112. The [first comparison](loading.png) shows Retail above V7. V7 and V5 passed, as did omission pairs R1/V8 and R3/V6. No promotion or engine defect.

Newly discovered level-up cases retain the measured inputs and add 60 frames after Rest before choosing attributes. The first selection moves from offset 300 to 360. The other three clicks retain their relative spacing. Existing stored replays and verification rules stay unchanged. The new timing expectation in `tests/test_play_sleep_discovery.py` failed before this change.

Trial `b3c66a938a5a4d59a702a7dff8490781` used `play investigate --build-id 135 --compare-build-id 151 --kind level_up --promote L5_terra_128`. Both builds compared against the same Retail captures.

| Case | Retail | [135, 5a9f1a04](level135.png) | [151, 30628bd6](level151.png) | Saved result on all three |
| --- | --- | --- | --- | --- |
| Activate and select | R2, R3 | V8, V6 | V10, V12 | Level 2 → 3, Speed 45 → 50, Willpower 35 → 39, Endurance 54 → 58. Other attributes unchanged, readiness cleared and major count 10 → 0. |
| [Omit interaction](omit.png) | R4, R1 | V5, V7 | V9, V11 | Level 2, all eight attributes unchanged, still ready at 10 major advances. |

All 12 records finished successfully. All Viblivion summaries reported headless rendering. RendererInfo showed HDR enabled, Bloom disabled and multisample type 0. The [promoted scenario](../../../scenarios/scripts/s_probe_level_up_0003904e_00030534_49700fb370.txt) tests the saved effect. Replaying the checkpoint adds no independent campaign credit.
