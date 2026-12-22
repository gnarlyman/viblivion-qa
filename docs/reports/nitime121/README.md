# NiTime QA for PR #121

> **Upstream status · 2026-12-20** — [#121](https://github.com/new-coke/viblivion/pull/121) closed without merging. [#139](https://github.com/new-coke/viblivion/pull/139) (`0e99f53`) superseded #121 and #138 for ~~[G-131](../../issues/G-131/README.md)~~. The ~~[G-155](../../issues/G-155/README.md)~~ stall in `s_nitime_door_aged` (V#12680/12719) belongs to #121. This report did not test #139.

**Hold for save compatibility and animation fixes.** The new clock fixes the Bravil door freeze at all five tested rates. Two independent aged saves from this revision stalled the original game at the same frame. The game also lost loop position on reload and counted elapsed time twice after a rewind in compiled controls. No upstream changes were made.

## Revisions and method

Clean build **307** is [base 60e48ad](https://github.com/new-coke/viblivion/commit/60e48ad62add4930749780e3a5f38bfe656b1455). Clean build **311** is [PR #121 at 6145aa7](https://github.com/new-coke/viblivion/commit/6145aa7c5d9949f7501f86a23ae6d11d0c8adf51). QA started at `28d79c1194289a3987a527c475a6c963ffbcdf15` with existing local edits. The game builds use isolated worktrees, no stacked PRs and the SHA-256 verified pinned minimp3 header because the local dependency copy was unreadable. The [run ledger](runs.csv) records builds, IDs, settings, attempts and artifact paths. Runs beginning with V#12679 are the retest. Successful captures used the headless shim, real Vulkan, HDR on, Bloom off and multisample type 0. Rates are virtual updates per second.

The [219-file inventory](double_inventory.csv) records diff counts, textual NiTime occurrences and lines with explicit narrowing helpers. The PR changed during testing. Relative to the [first revision and its measurements](first_revision.md), only NiTime.h and an ActiveEffect comment changed. The new header uses one eight-byte double, ordinary arithmetic and fmod for wrapping. The earlier double-double low-part tests in the [controller and particle audit](core_audit.md) no longer apply. The control flow in the [save audit](save_audit.md) and the [world and platform audit](world_audit.md) is unchanged. Those reviews link to the first revision. The evidence below is from the newer one.

## What a player would see

ULP means **unit in the last place**. It is the distance to the next number a clock can store. A float has 24 significant binary digits including the leading bit. At one second the next tick is about 0.12 microseconds away. From 36.4 hours the ticks are 15.625 milliseconds apart. A fixed 60 Hz frame of 16.67 ms rounds to one tick, so this clock runs 6.25% slow. At 72.8 hours it jumps by 31.25 ms per frame. At 145.6 hours each frame adds less than half a tick, so the stored value stays still. At 240 Hz that last failure already occurs at 36.4 hours. These thresholds assume adding individual frame deltas to a float. Variable steps and scaled clocks behave differently.

A door uses the difference between two timestamps to decide how far to move. When the timestamps stay equal it never moves. [NiTime](https://github.com/new-coke/viblivion/blob/6145aa7c5d9949f7501f86a23ae6d11d0c8adf51/src/Gamebryo2.0/CORELIBS/NiMain/NiTime.h) gives the clock much finer ticks and prevents automatic conversion to float. At 10,000 hours the gap is about 7.45 nanoseconds. At 100 years it is about 0.48 microseconds. This measures spacing. Repeated rounding can still accumulate drift.

## Save and animation results

| Claim | Verdict and evidence |
| --- | --- |
| ~~[G-131](../../issues/G-131/README.md) · aged door stuck~~ | **Passed** on #121. Original [600k test](../../../scenarios/scripts/s_door_abomb_freeze.txt) V#12681/12683. [Aged](../../../scenarios/scripts/s_nitime_door_aged.txt) V#12682/12680, repeated on V#12719. Base stayed shut. Head opened and closed. Both [fresh controls](../../../scenarios/scripts/s_nitime_door_fresh.txt) V#12686/12685 worked. [Captures](double_door.jpg) · [repeat](double_probes.jpg). |
| Door at five rates | **Passed** on #121. [30 Hz](../../../scenarios/scripts/s_nitime_door_30.txt) V#12693/12694. [60, 120, 240 and 1,000 Hz](../../../scenarios/scripts/s_nitime_door_fast.txt) V#12695/12696, 12698/12697, 12687/12688 and 12690/12689. [Base above head at each rate](double_rates.jpg). |
| Quickload and incoming older saves | **Passed for loading and continued play.** Both aged head runs reversed game hour at frame 1602 after F9 and resumed. Build 311 loaded R#10012 and base V#12682 in V#12691 and V#12692. [Resume captures](double_resume.jpg) · [script](../../../scenarios/scripts/s_nitime_resume.txt). Exact subframe continuity remains unverified. |
| [G-155](../../issues/G-155/README.md) · outgoing Retail saves | **Failed.** Aged V#12680 and V#12719 stopped at frame 639 after 65.3 s each. Aged base and fresh head re-saved in under 25 seconds. In copies of V#12680, changing only two animation offsets to 2.00000 seconds allowed loading. At 2.00001 seconds Retail stalled. All completed exports still had two discrete differences. [Analysis](compatibility.md) · [hashes and 16 attempts](cross_save.csv). |
| Animated loop position | **Failed in compiled game functions.** Base preserved 25/25 cases. Build 311 source preserved 17/25. At double speed in a two-second loop, saving at 3.75 seconds changed key time from 1.5 to 0.5. Weighted time needs its period in key-time units. At normal speed the first exact endpoint returns at 0 instead of 2. [Control code](../../../tools/nitime121_controls.py) · [data](controls.csv). |
| Controller rewind | **Failed in compiled game functions.** Forward APP_INIT input 10, 12, 11, 12 s yielded 0, 2, 1, 2 on base and 0, 2, 2, 3 on head. Dropping the negative step but moving the previous timestamp counts the replayed second twice. Player-visible incidence remains unverified. |

The [read-only archive scan](../../../tools/nitime121_assets.py) examined the first controller sequence in each of 2,457 KF files from the installed Oblivion and Shivering Isles mesh archives. All 1,149 loops used frequency 1. Of those, 155 had keys from 0 to 2 seconds, matching the endpoint control. This establishes that the range ships. It does not prove a save occurred exactly at the endpoint, that endpoint poses differ, or that the path serialized those assets. The seven other failing combinations used non-unit frequency. Runtime changes, embedded NIF sequences, loose files and mods were outside this scan. [Counts](assets.csv).

## Subsystem evidence

**Passed for sampled clock steps.** Diagnostic builds 309 and 312 applied [matching QA probes](../../../tools/nitime121_probe.py) to base and head, separately from clean captures. Seven 60 Hz pairs V#12708–12718 and V#12720–12722 seeded 36 million seconds. At clock magnitudes of at least 35 million seconds, 690/690 nonzero requests on base rounded to zero. All 682 on head advanced in the requested direction with at most 3.73 ns error. The eight sites were cell time, actor animation, tree time, wind, leaf rock and rustle, clouds and precipitation. Samples are taken on early calls, powers of two and every 4,096 calls per thread. Setting an initial age does not simulate all intervening events.

The [sky scenario](../../../scenarios/scripts/s_nitime_sky.txt) added five more pairs. This table includes every sampled nonzero request at the eight sites in each pair. All **1,299** head steps across both groups advanced in the requested direction and stayed within half the local double spacing. Wind rescaling took its clock to 208 million seconds in the 1,000 Hz test, explaining the larger bound there. [Clock ledger](clocks.csv) · [paired sky captures](double_sky.jpg).

| Hz | Seed hours | Base / head V# | Zero steps on base | Zero steps on head | Max head error, ns |
| ---: | ---: | --- | ---: | ---: | ---: |
| 30 | 50 | 12731 / 12732 | 24/102 | 0/102 | 0.015 |
| 60 | 1,000 | 12729 / 12730 | 110/110 | 0/110 | 0.233 |
| 120 | 200 | 12727 / 12728 | 119/119 | 0/118 | 0.047 |
| 240 | 10,000 | 12723 / 12724 | 127/127 | 0/128 | 3.260 |
| 1,000 | 10,000 | 12725 / 12726 | 159/159 | 0/159 | 12.923 |

* **Passed for scene recovery and activity.** [Storm and self-cast](../../../scenarios/scripts/s_nitime_storm.txt) V#12633/12705 and [Blackwood pumps](../../../scenarios/scripts/s_nitime_pump.txt) V#12684/12679 recovered after reload. [World captures](double_world.jpg). Diagnostics also recorded QPC increments, active effects, magic hits, shader alpha, CPU and GPU particle updates and temporary node activity. Face, GPU, particle and temporary-node samples measure observed deltas only. Exact poses, particle counts and shader phases remain unverified.
* **Passed for dialogue entry.** [Speaker probe](../../../scenarios/scripts/s_probe_dialogue_00032a17_0001fbb9.txt) V#12721/12722 reached a speaker and subtitle. [Frames](double_probes.jpg). FaceGen had positive deltas. Exact lip sync remains unverified.
* **Passed for execution only.** City V#12603/12707, swimming and horse V#12629/12704, ranged magic V#12627/12706. The broad world comparison reused matching base captures. These runs do not establish exact physics or combat parity.
* **Unverified for affected actions.** Legacy wave 3 particles V#12628/12699, wave 4 bound/summon V#12626/12702, traps and shaders V#12590/12703 and Roxey Inn V#12601/12700 had console errors. The barter timeline hit a trespassing message. These scripts cannot support action-level verdicts. Individual Havok controllers, every shader branch, audio playback, every text key and mod combinations remain unverified.

## Remaining timing paths

The [boundary controls](../../../tools/nitime121_boundaries.py) compile the relevant game code with synthetic inputs and stub dependencies. [Results](boundaries.csv) apply to base and head. These tests measure calculations. A visible symptom still requires a reachable object and the corresponding game state.

| Domain | Result |
| --- | --- |
| AI and magic projectiles | **Failed on both for steady delivery.** At 90,000 s, actor and projectile consumers saw 16/144 and 112/240 zero deltas per second. They caught up over that second. From 99,999.75 s at 60 Hz, crossing the process reset delivered only 0.984375 s. The public clock still returns float. |
| Rain shader | **Passed for one axis on head, failed for diagonal motion on both.** At 36 million seconds the head single-axis upload changed by 0.0166664 s. With two moving axes it changed by zero because the fallback casts the full time to float. The base single-axis control also stalled. Assets that reach the fallback remain unverified. |
| Magic and temporary effects | **Failed on both for artificially aged effects.** With eight seconds remaining at 60 Hz, the float expiry test triggered at update 361 instead of 480. A temporary effect starting at 36 million seconds gained no age over 600 updates. Newly created effects passed both controls. Effect age and world age are independent. |
| Platform counters and weather sound | **Failed on both at long uptime.** The sky sound retry allowed a second check after 32 ms against a 1,000 ms interval with the host clock above 2³¹ ms. Elapsed subtraction handled one unsigned rollover, but a four-byte playtime total at 0xfffffff0 became 16 after 32 ms. Audio fade and thunder deadlines are source risks only. |

For process rows the fields after the test name are seed, rate, actor and projectile zero counts and total actor seconds. Rain gives diagonal flag, seed, first upload and change. Magic gives starting age, temporary age gain and expiry update. Platform gives start, two retry decisions and accumulated time. Total gives stored milliseconds.

## Performance and design

**Passed for native arithmetic cost.** In the [MSVC benchmark](../../../tools/nitime121_cost.cpp), median nanoseconds per dependent addition were 0.183 for integer ticks, 0.368 for float, 0.381 for double and 0.376 for the new NiTime. The [old double-double wrapper](cost.csv) took 3.976 ns in its own run. Each test used /O2 and /fp:precise, 11 trials and two million adds per trial. [New raw values](double_cost.csv) list the second, median and tenth sorted timings. The loop includes input reads. A faster addition does not establish faster rendering.

**Unverified for a small whole-game change.** Four alternating [outdoor](../../../scenarios/scripts/s_nitime_outdoor.txt) pairs on the RTX 4090 averaged 2.686 ms per frame on base and 2.636 ms on head. The observed mean fell 1.9%, with one pair moving in the opposite direction. These data do not establish a speedup or a slowdown. There were two unrelated AI sessions active at batch checks. [Captures](double_perf.jpg) show NPC traffic varied. Each pair used one test game at a time. The [measurements](perf.csv) average three 1,000-frame windows ending at 2999, 3999 and 4999 from the real present hook in shim.log. FPSFrames.csv uses virtual time and was excluded.

| Pair | Base ms/frame | Head ms/frame | Head change |
| --- | ---: | ---: | ---: |
| V#12733/12734 | 2.844 | 2.649 | −6.9% |
| V#12736/12735 | 2.720 | 2.608 | −4.1% |
| V#12737/12738 | 2.559 | 2.368 | −7.4% |
| V#12740/12739 | 2.621 | 2.917 | +11.3% |

**Recommendation.** Keep one double for simulation, take integer differences from a monotonic counter for real elapsed time, and only narrow short deltas or bounded phases. A signed nanosecond counter can cover roughly 292 years. Rounding every 240 Hz frame independently to 4,166,667 ns added 3.33 µs over 10,000 frames. Accumulating a double 1/240 s at 36 million seconds added 34.77 µs over those frames. Subtracting integer deadlines kept error below 1 ns. Use tick differences or carry the remainder if long-run rate matters. An integer representation alone cannot guarantee deterministic physics or fix legacy save interpretation.

## How to rerun and decide

Start with the [build and CLI instructions](first_revision.md#rerunning-the-qa-checks). Substitute 311 for 308, 312 for 310, V#12680 for V#12606 and the diagnostic argument `double` for `head`. Use fresh report paths. All QA changes live in this repository. The nine new scenarios are outside automatic confirmed sweeps. The existing canopy scenario already disabled end saves in its index entry. The checkpoint exclusion was aligned with that entry alongside the two new short door cases.

```powershell
.\.venv\Scripts\python.exe tools\nitime121_controls.py
.\.venv\Scripts\python.exe tools\nitime121_boundaries.py
.\.venv\Scripts\python.exe tools\nitime121_assets.py
.\.venv\Scripts\python.exe tools\nitime121_offsets.py E:\ViblivionQA\artifacts\vib_run_12680\saves\qa_rb.ess E:\ViblivionQA\reports\nitime121\new_controls
```

Run cross-save separately on each private fixture. Never use these modified saves for normal play. The ledger includes 158 Viblivion attempts across both revisions, including the eight discarded setups and two diagnostic timeouts documented in the earlier report. All 62 retest runs completed. The latest QA run passed 2,588 tests with one deprecation warning. Ruff passed.

Before sign-off, require both aged exports to reach gameplay and write a Retail save, reload that result in the candidate, preserve every loop key position, and verify rewind, pause and reset independently. Recheck each clock at representational boundaries with a failing base control. Add probes at the final consumer whenever an intermediate precise clock is later converted to float. The evidence supports the tested paths only.
