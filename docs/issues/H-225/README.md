# ~~H-225 - Retail and shim state logs label a completed frame differently~~

**Harness / QA Comparator. Fixed locally, 15 December 2026.** A matching walk appeared to differ by one step when comparing positions at the same frame number. A door probe could also attribute a transition to an input that had yet to occur.

## Cause and correction

The [Retail input device](../../../tools/retail_standins/dinput8.cpp#L62) reports a poll using the current counter. The [Retail Present handler](../../../tools/retail_standins/d3d9.cpp#L494) increments that counter before sampling state. The [shim Present handler](../../../tools/vib_shim/vib_sdl2_shim.cpp#L5621) samples before incrementing it. For input delivered on tick 63, the first state that could include its effect is Retail 64 or shim 63. Movement can take more updates to start. This ordering alone tells us nothing about which engine begins moving sooner.

The [state comparator](../../../src/vibqa/compare/state_diff.py) now pairs Retail key `n+1` with shim key `n` for fixed 60 Hz comparisons with explicit shim script timestamps. It pairs only the overlapping interval and keeps the original frame IDs. Same-engine, legacy unclocked, Tier-0, mixed-rate and jitter comparisons retain their prior rules. Raw input schedules, game clocks and the [existing screenshot correction](../H-74/README.md) stay unchanged. Report cache version 10 includes the applied offset and the position difference before the existing tolerance for nearby samples.

The [probe verifier](../../../src/vibqa/probes.py) includes the Retail sample labeled with the delivered input tick in the precondition. Its first post-input sample is one frame later. On the shim it maps the script tick to the physical world frame before checking the observation window. A load can hold the script clock. Ambiguous or missing ticks in a clocked trace fail the check. Probe fingerprint version 4 refreshes older Retail goldens. Tests include [frame zero and persistent divergence](../../../tests/test_state_diff.py), [early transitions and held clocks](../../../tests/test_play_investigation.py) and [late device polling](../../../tests/test_probe_effects.py).

## What changed in the tutorial fights

[All 16 comparisons](combat.json) reuse the original captures from [G-123](../G-123/README.md) on builds 135 and 151. The approach metric is the mean horizontal gap in game units from script start (63) up to the first attack tick, excluding that tick. The last column uses the corrected pairing at the final attack tick. These are player coordinates. Neither the position of the rat nor a confirmed hit is measured.

| Target | Before | Aligned | Last attack | Same tick with attacks omitted |
| --- | ---: | ---: | ---: | ---: |
| `00159838` | 2.62261 | 0.00839 | 38.74 to 38.96 | 4.21 |
| `00038818` | 2.12377 | 0.00029 | 34.05 | 45.17 |

The approach now agrees closely. Both differences in actor life state persist as low-priority replay observations. Re-evaluating the 140 archived captures from 12 investigations preserved every interaction verdict. No combat cause has been established.

## Checks outside the tutorial

The [control measurements](state_checks.json) show before and after values in that order. On build 153, maximum paired 3D distance in `s_walk` (R#5492 / V#9390) fell from 4.3774 to 0.0005. In `s_strafe` (R#5493 / V#9389) it fell from 2.3331 to 0.0003. Previously the nearby-sample tolerance absorbed these differences in the final score.

Across 87 comparable archived pairs on 151 and 153, the correction applied to 85. Maximum paired 3D distance decreased in 57, increased by 0.009 units in one and stayed constant in the rest. Eight pairs with existing cell mismatches gained one mismatched sample each. No cell or mode pass/fail decision changed. One additional pair (`s_actor_script_cmds`) had no comparable track in either check. Full local measurements are in `ai_investigations/h225_state_recheck.json`.

## Fresh build 151 sweep

Batch 509 ran the five registered interactions at 60 Hz with fresh Retail captures. All ten runs passed their individual effects, input checks and starting conditions. All port runs were headless. HDR was on, Bloom off and multisampling zero. The overall image and state comparisons still show [G-122](../G-122/README.md) and the differing paths of the registered rat encounter. The local report is `ai_investigations/h225_probes_151.json`.

| Interaction | Retail | Viblivion | Overall | Visual / state |
| --- | --- | --- | --- | --- |
| Sanctum door | [R#9491](run_9491_sheet.png) | [V#9500](run_9500_sheet.png) | PARTIAL_MATCH | 79.64% / 89.03% |
| Take All | [R#9492](run_9492_sheet.png) | [V#9497](run_9497_sheet.png) | CLEAN_MATCH | 99.96% / 100% |
| Baurus conversation | [R#9493](run_9493_sheet.png) | [V#9498](run_9498_sheet.png) | NEAR_MATCH | 99.21% / 100% |
| Rat `00038176` | [R#9494](run_9494_sheet.png) | [V#9499](run_9499_sheet.png) | DIVERGED | 73.72% / 75% |
| Baurus' Key | [R#9496](run_9496_sheet.png) | [V#9501](run_9501_sheet.png) | CLEAN_MATCH | 99.98% / 100% |
