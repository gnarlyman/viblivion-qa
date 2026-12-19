# AI-140 · Greeting reward crossed the dialogue transition frames

_Formerly H-334._

**Harness / QA Comparator · fixed locally** in `probe_effects.py`. Build 135. The independent investigator isolated an unscripted greeting from `L5_terra_43_t00109` (save SHA-256 starts `b823142175d9`). Its input led to a 50 gold payment at the start of dialogue. The probe starts with 54 gold.

In private investigation `71858effcfb549b38b6a94f1c30e5c54`, R1/V8 and R3/V5 all had a fresh physical save with 104 gold, yet the verifier rejected the opening and closing frames. Each trace contained one frame of mode 5, 3,359 in mode 2, 44 in mode 4 and 183 in mode 1. Omissions R4/V7 and R2/V6 stayed in gameplay throughout, with 54 gold. Promotion was withheld.

The verifier now admits the transition modes only in order around sustained dialogue. It still requires continuous samples, matching speaker evidence, position and input, a stable return to play and the saved gold delta. `tests/test_probe_effects.py` includes failing controls for broken evidence.

Investigation `7ee30aba131c4125b6cfdfda257ab610` repeated both treatments twice. [Retail R3](retail.png), [135 V6](v135.png), [151 V10](v151.png) and R4/V8/V12 paid exactly 50. R2/[V5](omit.png)/V9 and R1/V7/V11 retained 54. Both private batches finished, all eight V captures headless with HDR on, Bloom off, MSAA 0. The investigator promoted [the permanent scenario](../../../scenarios/scripts/s_probe_greeting_reward_000234c7_00000804_290da301ad.txt). No game defect.
