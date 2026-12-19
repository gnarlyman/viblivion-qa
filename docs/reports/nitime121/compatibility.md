# Retail load stall after a long-running game

**Failed · Game Issue / Save-load / animation and particles.** [#121](https://github.com/new-coke/viblivion/pull/121) can write an ESS that the original 32-bit engine cannot finish loading. This is a PR-specific interoperability regression on top of the original engine's float timing limitation. Field sizes alone do not guarantee compatibility.

## Retest on single-double build 311 at 6145aa7

Two independent [aged Bravil](../../../scenarios/scripts/s_nitime_door_aged.txt) saves had cell time 38,377,040 s and Idle offsets 2.1240005493164062 s on both references. The [save code](https://github.com/new-coke/viblivion/blob/6145aa7c5d9949f7501f86a23ae6d11d0c8adf51/src/TESShared/BSAnimGroupSequence.cpp#L375-L388) still reduces the offsets. The [ledger](cross_save.csv) records hashes and paths for all 16 attempts. Rows beginning with `cross_double` are this retest.

| Source or change | Retail result | Wall time |
| --- | --- | ---: |
| Build 311, V#12680 and repeat V#12719, aged | **Failed** at frame 639 twice | 65.30 s each |
| Build 307, V#12682, aged | Reached 1110 and re-saved | 24.65 s |
| Build 311, V#12685, fresh | Reached 1110 and re-saved | 24.85 s |
| V#12680, both offsets at 1.99999 s | Reached 1110 and re-saved | 25.05 s |
| V#12680, both offsets at 2.00000 s | Reached 1110 and re-saved | 26.45 s |
| V#12680, both offsets at 2.00001 s | **Failed** at frame 639 | 65.51 s |

The [fixture generator](../../../tools/nitime121_offsets.py) recreated all three variants byte for byte. Only the two four-byte offsets at positions 711887 and 712552 were changed. The tie goes to the even timestamp in this fixture. The result at exactly two seconds can change when the neighboring timestamp is even instead. Each completed Retail export still had two discrete differences from its input. These controls establish load completion only.

In the other direction build 311 loaded R#10012 in V#12691 and V#12682 in V#12692, accepted activation and saved again. [Resume frames](double_resume.jpg) · [aged and fresh door](double_door.jpg) · [repeat and diagnostic frames](double_probes.jpg). The quickload check uses F5/F9. The specific file imported into Retail is the separate manual checkpoint made during the same opening.

## Earlier evidence at 68bbcd4

Two independent [aged Bravil runs](../../../scenarios/scripts/s_nitime_door_aged.txt) on clean build 308 saved during opening. Both `qa_rb.ess` files stall at frame 639 in the Retail oracle. No round-trip ESS was produced. [The first nine results](cross_save.csv) include input hashes, actual durations, last frames and artifact paths. All used private copies and the same Retail oracle. No user saves were edited.

| Seed and change | Retail result |
| --- | --- |
| Head V#12606 and repeat V#12640, unchanged | **Failed**, 180.29 s and 67.33 s, both stopped at frame 639 |
| Base V#12605 aged, unchanged | Loaded and re-saved in 25.05 s |
| Head V#12608 fresh, unchanged | Loaded and re-saved in 24.65 s |
| Head V#12606, substitute the aged base cell time | Still stalled at 639 |
| Base V#12605, substitute the aged head cell time | Loaded and re-saved |
| Head V#12606, change only cell time to 1,038 s | Loaded and re-saved |
| Head V#12606, retain its high clock, change the two Idle offsets to 1.9 s | Loaded and re-saved |
| Base V#12605, retain its high clock, change just the Idle offset of 00085AE6 to the head value | Stalled at 639 |

In every completed control the full ESS comparator still reported two differences, world grid and the player NPC record. The loading and re-saving verdict is separate from exact state parity. This test uses the harness Retail oracle. No independent stock-install reproduction or live Retail instruction trace was taken.

The reverse direction worked on the tested seeds. Build 308 loaded the aged Retail R#10012 checkpoint in V#12677 and the aged base V#12605 checkpoint in V#12678, advanced the door, responded to activation and wrote a new save. [Captures](resume.jpg) · [resume scenario](../../../scenarios/scripts/s_nitime_resume.txt) · [seed staging tool](../../../tools/nitime121_resume.py).

## Why 2.124 seconds matters

Both head checkpoints stored 38,377,040 seconds of cell time. In both base saves the corresponding value was 38,377,036. The `Idle` sequences on REFRs `00085AE6` and `00085AEA` stored relative offsets of 38,376,004 seconds on base and 2.124000310897827 seconds on head. The [new loop reduction](https://github.com/new-coke/viblivion/blob/68bbcd48d607e191f9db9eaf558b2f8893b3ce4f/src/TESShared/BSAnimGroupSequence.cpp#L375-L388) removes completed cycles.

The [base load code](https://github.com/new-coke/viblivion/blob/60e48ad62add4930749780e3a5f38bfe656b1455/src/TESShared/TESObjectREFR.cpp#L7290-L7312) explains the observed boundary. At this age adjacent float timestamps are four seconds apart. Restoring a relative offset of 2.124 s via subtraction and addition rounds it to four seconds. Particle replay begins one tick behind and tries to catch up in twenty 0.2-second steps. Each step rounds back to the same value, so the loop cannot terminate. A 1.9-second offset rounds to zero, skipping replay. The PR's own loader uses a wider clock. Changing that loader cannot change how Retail reads a save.

The offset swaps show a causal file-level trigger. The specific Retail loop is inferred from the matching source and rounding behavior. Treat 1.9 as a diagnostic input only. Blindly clipping or zeroing offsets would discard animation state.

## Regression controls

In these six captures the four-byte cell time was at file offset 148606, immediately following bytes `00000300780d00000100b91200000200`. That position is fixture-specific. For the two 33-byte REFR payloads the first 11 bytes were `00001d0001000449646c65`. Only the next four bytes were replaced in the offset controls. The state, last time, weighted time and destination fields were left intact. The ledger records the exact SHA-256 of each modified copy.

Retest a fix using the same scene, save during opening, and include just-below, equal-to and just-above half-ULP loop offsets at multiple cell ages. Check Retail reaches gameplay and produces a save, then reopen it in Viblivion, compare loop pose and inspect particle recovery. A solution must keep the exported playback state consistent with the legacy clock and its replay step.
