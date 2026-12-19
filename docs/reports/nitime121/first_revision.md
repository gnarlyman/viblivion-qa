# Historical NiTime QA at 68bbcd4 · PR #121

[Current audit](README.md) covers the newer single-double revision. The remainder of this page describes 68bbcd4 only.

**Hold for save compatibility and animation fixes.** The Bravil door freeze is fixed in the tested builds. The same change can produce an aged save that Retail cannot finish loading. Compiled tests also show incorrect loop positions on reload and incorrect elapsed time after a rewind.

## Scope and evidence

The [open PR](https://github.com/new-coke/viblivion/pull/121) was pinned on 2026-12-18. Clean x64 builds 307 and 308 use [base 60e48ad](https://github.com/new-coke/viblivion/commit/60e48ad62add4930749780e3a5f38bfe656b1455) and [head 68bbcd4](https://github.com/new-coke/viblivion/commit/68bbcd48d607e191f9db9eaf558b2f8893b3ce4f). No other PRs were stacked. Both compiled all 1,607 units. A separate copy of the pinned minimp3 header passed the SHA-256 check in the game dependency script. The installed copy was unreadable. QA started from `28d79c1194289a3987a527c475a6c963ffbcdf15` with existing local edits.

* [All 219 changed files](inventory.csv) with line numbers of explicit narrowing helpers. This inventory counts textual occurrences, including helper definitions. See the [core and particle review](core_audit.md), [save review](save_audit.md) and [world and platform review](world_audit.md) for call paths, unchanged consumers, boundaries and limits.
* [Run ledger](runs.csv) with IDs, settings, rejected attempts, screenshot counts and artifact directories. Successful captures use headless SDL shim and real Vulkan at 640×480, HDR on, Bloom off, multisample type 0. Timelines run at virtual FPS. Normal 60 Hz uses the 16/17 ms Retail cadence. Other rates use the shim's high-resolution clock. Shots in this report are contact sheets of actual captures. The ledger locates the original PNGs, logs and saves.
* Diagnostic builds 309 and 310 use the [QA-only probes](../../../tools/nitime121_probe.py) on the corresponding revisions. Both start selected clocks at the supplied seed. Only head has the new QPC accumulator. These builds do not contribute performance data. A large starting timestamp exercises resolution, without simulating every event during thousands of hours.

## In-game verdicts

| Claim and scenario | Result and evidence |
| --- | --- |
| ~~G-131 · Bravil door freezes~~ | **Passed on #121.** [Original 600k scenario](../../../scenarios/scripts/s_door_abomb_freeze.txt) V#12609/12610. [Aged door](../../../scenarios/scripts/s_nitime_door_aged.txt) V#12605/12606, repeated V#12639/12640. Base stays closed. Head opens and closes. [Fresh controls](../../../scenarios/scripts/s_nitime_door_fresh.txt) V#12607/12608 both work. [Door captures](doors.jpg). |
| High FPS and low FPS | **Passed on #121.** The same activation fails on base and opens on head at all five rates. [30 Hz](../../../scenarios/scripts/s_nitime_door_30.txt) V#12651/12652, [60, 120, 240 and 1,000 Hz](../../../scenarios/scripts/s_nitime_door_fast.txt) V#12647/12648, 12645/12646, 12636/12635 and 12641/12642. [30/60/120/1,000 captures](rates.jpg) and [240 captures](fast240.jpg). Camera distance differs across rates. Compare within a rate. |
| Door quickload and continued play on head | **Passed for completion.** Both aged pairs show F9 and an in-game hour reversal at frame 1602. The manual checkpoint stored 38,377,036 s on base and 38,377,040 s on head. The console multiplier overshoots the nominal 36 million seconds. Head resumed and closed the door. This does not prove exact subframe continuity. |
| [Rain, magic and weather](../../../scenarios/scripts/s_nitime_storm.txt) and [Blackwood pumps](../../../scenarios/scripts/s_nitime_pump.txt) | **Passed for scene recovery.** V#12596/12595 and 12633/12634, V#12599/12600 and 12637/12638. The weather, self-cast and pump scenes return after F9. Seeded reloads V#12611/12618 and 12615/12617 also logged the restored clock. Exact particle population, lifetime and shader phase remain **unverified**. [Effects](effects.jpg), [aged captures](probes.jpg) and [paired frames](reference.jpg). |
| Ordinary regression coverage | **Passed for execution and selected visuals.** City V#12603/12604, ranged magic V#12592/12591 and 12627/12630, swimming and horse V#12593/12594 and 12629/12632. [Paired views](reference.jpg). Differences in the horse and spell runs recur. The same inputs alone do not attribute the differences to a particular timer. |
| Broad legacy timelines | **Unverified for affected actions.** Both sides have console errors in the wave 3 particle, wave 4 bound/summon and trap/shader scripts and Roxey Inn. The bound/summon comparison changed from −1.08 to +8.29 percentage points versus cached Retail on repeat. The dialogue/barter script shows a trespassing message. No regression verdict from these scores. See the ledger and dedicated probes below. |

## Save, animation and clock boundaries

**Failed · [Retail compatibility investigation](compatibility.md).** Two independent aged #121 saves stopped Retail at frame 639. Moving a single four-byte animation offset from the PR into the working base save reproduced the stall. Reducing both affected offsets on a copy of the PR save restored loading. The opposite direction passed on the tested old saves. [Cross-save ledger, first nine rows](cross_save.csv) · [Retail and base saves loaded by #121](resume.jpg).

The [compiled controls](../../../tools/nitime121_controls.py) extract the pinned save, load and playback bodies and the elapsed-time portion of the controller. A memory stream supplies the 0x71 record format. [Results](controls.csv) list revision, test, inputs and outputs.

* **Failed · Game Issue / animation save.** Base preserved 25/25 loop positions. Head preserved 17/25. A two-second loop at double speed saved at 3.75 s comes back at key time 0.5 instead of 1.5. Weighted key time must be reduced in key-time units. Preserve the endpoint convention. Both revisions wrote 20 bytes. The controls use synthetic sequence parameters. No shipped animation was identified as exhibiting all eight failures.
* **Failed · Game Issue / controller rewind.** The forward APP_INIT case at 10, 12, 11, 12 s gives 0, 2, 1, 2 on base and 0, 2, 2, 3 on head. Dropping the negative step while updating the previous timestamp double-counts replayed time. Test ordinary progression, rewind, explicit reset and pause independently.
* **Unverified · remaining consumers.** A float view still feeds process timing for actors and magic projectiles, precipitation can fall back to a large float for multi-axis motion, and independent playtime, audio and weather tick counters still roll over. The shader clock changes behavior during stalls or time scaling. The cache omits playback direction on both builds. These are distinct from the verified door fix. See the linked audits before treating a code risk as a player-visible regression.

## Direct clock observations

**Passed for sampled additions.** In the six 60 Hz diagnostic pairs V#12611–12622, the 604 high-clock samples on head across cell, actor, tree, wind, rock, rustle, cloud and precipitation matched the requested increment. All 606 corresponding base samples rounded to zero. This subset uses absolute clock magnitude ≥35 million and nonzero requests. Sampling occurs on early calls, powers of two and multiples of 4,096 per thread. [Per-run clocks](clocks.csv) include state restored by the loader. Original samples are in each diagnostic run's Repro.log.

The short [sky and self-cast scenario](../../../scenarios/scripts/s_nitime_sky.txt) exercised the same eight additions at other rates. The comparison uses the supplied delta at each call site. Each row counts all sampled nonzero requests in that pair. It does not measure absolute real-world timing accuracy. [Paired captures](sky.jpg) show the same row order, base above head.

| Virtual Hz | Seed hours | Base / head V# | Base steps rounded to zero | Head steps equal to input |
| ---: | ---: | --- | ---: | ---: |
| 30 | 50 | 12671 / 12672 | 24/102 | 102/102 |
| 60 | 1,000 | 12676 / 12675 | 110/110 | 111/111 |
| 120 | 200 | 12673 / 12674 | 119/119 | 118/118 |
| 240 | 10,000 | 12667 / 12668 | 127/127 | 128/128 |
| 1,000 | 10,000 | 12669 / 12670 | 159/159 | 159/159 |

* **Passed for activity.** Head recorded positive CPU particle age deltas, temporary-node deltas, FaceGen updates, QPC increments, local magic hits, active effects, shader alpha and GPU particle update intervals. The log's face, temp, particle and GPU samples record an observed delta only. Startup, rollback, paused and reset samples may be zero or discontinuous. Magic lifetimes were left local. An old world with a newly cast spell does not prove accuracy for a spell that has itself been active for thousands of hours.
* **Passed for dialogue entry and face activity.** V#12662, 12664 and 12666 all passed the speaker probes, including actual Activate delivery and menu samples. [Dialogue views](faces.jpg). Two seeded base controls, V#12661 and 12663, timed out during loading. V#12665 completed. Exact lip-sync and expression parity remain unverified. These were artificial high-clock builds.
* **Unverified for exhaustive coverage.** The 25 arithmetic combinations cover five ages by five rates. The in-game rows sample that space. Untested paths include every modded sequence, individual Havok blend and force controllers, all shader fallbacks, all animation text keys, and multi-week platform counter wrap. No claim of sub-picosecond precision for rendered motion or serialized state follows from the clock samples.

## Performance and precision

Four [outdoor](../../../scenarios/scripts/s_nitime_outdoor.txt) pairs ran in alternating order with one game from this test at a time. The [raw values](perf.csv) use real wall-clock intervals from the shim's Vulkan present hook. Each run averages three 1,000-frame windows ending at 2999, 3999 and 4999, after load and before the final capture. Virtual FPSFrames.csv cannot measure performance here.

| Pair | Base ms/frame | Head ms/frame | Head change |
| --- | ---: | ---: | ---: |
| V#12653/12654 | 3.776 | 3.207 | −15.1% |
| V#12656/12655 | 5.341 | 6.586 | +23.3% |
| V#12657/12658 | 3.043 | 2.357 | −22.6% |
| V#12660/12659 | 2.608 | 2.338 | −10.3% |

**Unverified for a small whole-game cost.** Means were 3.692 and 3.622 ms. The direction changed, other sessions were active, and QA tests overlapped part of the measurement. These data do not establish either a speedup or a slowdown. This is one outdoor scene on an RTX 4090.

The [MSVC arithmetic benchmark](../../../tools/nitime121_cost.cpp) uses /O2, /fp:precise and the PR header. Each of 11 trials adds two million dependent steps. [Results](cost.csv) give the second, median and tenth sorted trial in ns/add, then the 10,000-step errors in ns for double, NiTime, independently rounded nanoseconds and integer deadlines. Median values were 0.183 ns for integer ticks, 0.372 for float, 0.370 for double and 3.976 for NiTime. Input loads and loop overhead are included. This isolates addition and excludes rendering, wrapping and memory traffic through scene objects.

**Design recommendation.** Use native counter ticks for the real-time source and a single double for simulation time unless a stricter requirement is demonstrated. Subtract timestamps before narrowing and wrap bounded phases before uploading floats. A double at 36 million seconds has about 7.45 ns spacing. Adding 1/240 repeatedly for 10,000 frames there drifted +34.77 µs relative to ideal time. Deriving elapsed time from an integer source avoids that accumulation. Rounding every 240 Hz frame to 4,166,667 ns introduces +3.33 µs over 10,000 frames. Carry the remainder or subtract integer deadlines instead. Integer timestamps alone cannot ensure deterministic simulation.

At 2¹⁷ s, float spacing is 15.625 ms. A 60 Hz update advances one step and runs 6.25% slow. At 2¹⁸ s it advances 31.25 ms, then at 2¹⁹ s it rounds to zero. At 240 Hz that freeze occurs at 2¹⁷ s. A signed nanosecond clock holds about 292 years in the positive direction. None of these representation choices repairs a save that discards the wrong loop information.

## Rerunning the QA checks

Use the repository virtualenv. Build the exact revisions with `build_viblivion_ref` in isolated worktrees, then use the assigned IDs. The fast door and sky scripts provide their own timed console commands. Adding automatic weather sync to those scripts changes the timeline. Use the ordinary 60 Hz scripts with weather sync. A measurement pair uses one game at a time to avoid the two samples competing for the GPU.

```powershell
.\.venv\Scripts\python.exe tools\nitime121_controls.py
.\.venv\Scripts\python.exe -m vibqa compare-builds 307 308 --shim --weather-sync --rerun --scenarios s_nitime_door_fresh,s_nitime_door_aged,s_door_abomb_freeze,s_nitime_pump,s_nitime_storm --report-out E:\ViblivionQA\reports\nitime121\repeat.json
.\.venv\Scripts\python.exe -m vibqa compare-builds 307 308 --shim --shim-fps 240 --rerun --scenarios s_nitime_door_fast --report-out E:\ViblivionQA\reports\nitime121\retry240.json
.\.venv\Scripts\python.exe -m vibqa compare-builds 307 308 --shim --weather-sync --parallel 1 --rerun --scenarios s_nitime_outdoor --report-out E:\ViblivionQA\reports\nitime121\performance.json
.\.venv\Scripts\python.exe -m vibqa cross-save E:\ViblivionQA\artifacts\vib_run_12606\saves\qa_rb.ess --direction viblivion_to_retail --json
.\.venv\Scripts\python.exe tools\nitime121_resume.py E:\ViblivionQA\golden\s_door_abomb_freeze\run_10012\saves\qa_end.ess 308
```

Diagnostic builds use `tools/nitime121_probe.py base` and `head` on disposable clean source trees after the clean executables are staged. The tool restores source files after linking. Use separate diagnostic labels and rebuild before reusing the incremental output for any other purpose. Set `VIBQA_NITIME_SEED` to seconds, default 36000000, and use the diagnostic IDs for `s_nitime_sky`. Clear that environment variable after the run. Never run the diagnostic build as a regular game.

The ledger includes 96 Viblivion attempts. Eight setup attempts were discarded for overlapping input, invalid activation, text cadence or a loading screen. The two diagnostic timeouts above remain recorded. The remaining 86 attempts completed, with the scenario limitations noted above. All nine new scripts remain outside automatic confirmed sweeps. Pytest passed 2,583 tests with a fresh temporary directory and one deprecation warning. Ruff passed. The pre-existing canopy scenario already disabled its end save in the index. Its matching checkpoint exclusion was registered alongside the two new fast door cases.
