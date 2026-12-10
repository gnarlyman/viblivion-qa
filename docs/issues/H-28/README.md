# H-28 (`P1`): Inter-Run Interference & Resource Contention

| Field | Value |
|---|---|
| **ID** | `H-28` |
| **Domain** | Harness / QA |
| **Category / Title** | Inter-Run Interference & Resource Contention |
| **Status** | **OPEN (`viblivion-qa` only)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Per-instance viblivion speed roughly halves under load: median `261` real frames/s alone, then `145` at 3, `156` at 6, `126–144` at 10–12 (`s_facegen_racemenu_chargen` `309 -> 130`). It runs uncapped (`iMaxFPS=0` in shim mode, `iPresentInterval=0`), so the shared bottleneck (GPU / CPU / disk) is unprofiled. The `46/59` failures at 12–15 concurrent runs (`V#637..V#691`, `exit=0`, `frames=0`) predate `TES4_ALLOW_MULTI=1` (`H-20`; see `G-21`'s note on `V#645`). Not yet shown: that viblivion results under load are identical to solo results (the virtual 60 Hz clock should make them so). Host-watch snapshots (`sandbox.py:391-430`) are taken per run, so any change to a watched directory is attributed to every overlapping run. Retail outlier `R#1008`: `4.6` fps / `1692s`, against `R#700` at `37.8` fps / `207s` for the same scenario (explained by the stand-in swap, `H-34`). **Update 2026-12-07:** the Retail side is resolved: parallel Retail captures stalled each other through focus loss (`H-39`); after the fix, width 4 gives `177` frames/s aggregate (median `45.9` fps per capture). Remaining: viblivion slowdown under load and its bimodal speed (`H-43`); per-run real fps and load are now recorded (`H-42`, Performance page)

## Evidence & References

[viblivion_runner.py:907](../../../src/vibqa/runners/viblivion_runner.py#L907), [sandbox.py:24,391-430](../../../src/vibqa/sandbox.py#L391-L430), `V#637..V#691`, `R#700`/`R#1008`

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- **H-28 (`P1`): Inter-Run Interference & Resource Contention** — **OPEN (`viblivion-qa` only)**:
  - **Per-instance slowdown:** median viblivion real frames/s by concurrent runs at each run's midpoint: `1`: `261`; `2`: `237`; `3`: `145`; `4`: `138`; `6`: `156`; `7`: `128`; `10`: `126`; `12`: `131`. Example: `s_facegen_racemenu_chargen` ran at `309` frames/s alone (`V#570`) and `130` at 11 concurrent (`V#720`). Aggregate throughput still rises with width, but the shared bottleneck is unidentified. viblivion runs uncapped in shim mode (`Display:iMaxFPS=0`, [viblivion_runner.py:907](../../../src/vibqa/runners/viblivion_runner.py#L907); `iPresentInterval=0`, [sandbox.py:24](../../../src/vibqa/sandbox.py#L24)), so every instance renders as fast as it can. That speeds up a single run but means instances compete for the GPU and CPU.
  - **Failures at high concurrency (explained; not a current problem):** at `>= 12` concurrent runs, `46/59` viblivion runs and `6/6` Retail runs did not finish `ok`, versus `1/161` viblivion at 4–7 concurrent. All of them come from one batch, `2026-12-06 18:19–18:22Z`: `49` runs (`V#637..V#691`) with `status=failed`, `exit_code=0`, `frames_run=0`, right after `OBSE: initialize`; the Retail runs in that window were `cancelled`. Per `G-21`'s historical note (`V#645`), these are the single-instance early exit from before `TES4_ALLOW_MULTI=1` was set (`H-20`), not a concurrency defect. The width benchmark below re-tests concurrency on current code.
  - **Determinism under load:** not yet verified. The shim's virtual 60 Hz clock should make viblivion results independent of wall-clock speed, but no test confirms that the same build and scenario produce identical output alone and at full width.
  - **Host-watch attribution:** [sandbox.py:391-430](../../../src/vibqa/sandbox.py#L391-L430) snapshots the watched host directories before and after each run. With overlapping runs, a host change caused by one run is flagged on every overlapping run.
  - **Retail outlier:** `R#1008` (`s_wave3_underwater_stealth_mounted`) ran at `4.6` fps (`1692s`), versus `R#700` at `37.8` fps (`207s`) for the same scenario and frame count. Cause unknown.
  - **Width benchmark (2026-12-07 08:11–08:21 local):**
    - **Method:** build `16` (`main-f3128e1`), `--shim --weather-sync`, the same 24 confirmed scenarios (`exit_frame` 1,372–2,869) with cached Retail goldens (`missing_retail=0`), run as a sweep at `--parallel-viblivion` 1, 4, 8, 12 and 16, plus a second width-1 control pass. CPU, GPU, VRAM, RAM and instance count were sampled every `~2s`. Host: `i9-13900KF`, `64 GB`, `RTX 4090`. Runs `V#1078..V#1221` plus the control pass.

      | Width | Sweep wall | Median frames/s per instance | Total frames/s | CPU % med / p90 | GPU % med / p90 | VRAM max | Failed runs |
      | ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
      | 1 | `136s` | `380` | `370` | `20 / 29` | `1 / 40` | `846 MB` | `0` |
      | 4 | `97s` | `151` | `490` | `33 / 39` | `11 / 39` | `1509 MB` | `1` |
      | 8 | `85s` | `81` | `591` | `35 / 47` | `31 / 94` | `2128 MB` | `0` |
      | 12 | `80s` | `66` | `625` | `39 / 57` | `62 / 100` | `2780 MB` | `0` |
      | 16 | `84s` | `47` | `596` | `57 / 79` | `100 / 100` | `3370 MB` | `0` |

    - **Throughput:** total throughput levels off between widths 8 and 12, and the GPU is saturated (`100%`) from width 12. Width 8 gives `95%` of peak throughput with GPU p90 at `94%`.
    - **Change:** the `--shim` default for `sweep --parallel-viblivion` and `compare-builds --parallel` is now `8` (was `4`). Retail width is unchanged at `4`, since this benchmark did not measure it.
    - **Stability:** no concurrency failures across 144 runs. The one failure, `V#1104` (`s_dialogue_barter`, width 4), was `0xC0000005` at frame 0 during the frame-4 render-thread shader compile, consistent with the startup crash in game issue `G-21`. The same scenario passed at every other width.
  - **Determinism under load:**
    - **Scores:** load does not make scores worse. The two solo passes differ from each other as much as solo differs from any width:

      | Comparison | Mean headline difference | Scenarios differing by more than 2 pp | Max difference |
      | --- | ---: | ---: | ---: |
      | Solo pass vs solo control | `4.44 pp` | `7/24` | `46.74 pp` |
      | Solo vs width 4–16 | `2.0–3.4 pp` | `4–8/24` | — |

      This run-to-run variance is tracked separately as `H-31`.
    - **Timing:** load does perturb timing. The number of scenarios whose `frames_run` differs from the first solo pass rises with width: `3/24` for the control, `6` at width 4, `5` at 8, `10` at 12, and `12` at 16.
  - **Remaining:**
    1. Measure Retail width the same way.
    2. Decide whether to cap or pace viblivion FPS at width 12 and above, where the GPU saturates and frame counts drift.
