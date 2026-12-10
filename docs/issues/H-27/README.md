# ~~H-27 (`P1`): Parallel Utilization & Scheduling~~

| Field | Value |
|---|---|
| **ID** | `H-27` |
| **Domain** | ~~Harness / QA~~ |
| **Category / Title** | Parallel Utilization & Scheduling (Host Mostly Idle) |
| **Status** | **RESOLVED IN `viblivion-qa`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

On a 24-core / 64 GB / RTX 4090 host, most batches run at 1–3 instances: 7 of 14 bulk run windows since 2026-12-05 peaked at 1 viblivion instance; the 2026-12-07 00:21 batch averaged `1.1` concurrent viblivion runs over `1979s`. The web `vibqa worker` runs one job at a time (`worker.py:365-380`). `vibqa sweep` defaults to `4/4` (`cli.py:1308,686`), starts the longest scenarios last (`cli.py:718`, sorted by `exit_frame` ascending, causing a long tail), and runs `compare_runs` inside the viblivion slot (`cli.py:911`), so that slot runs no game while comparing. Retail is the slowest stage (`~35–52` real fps vs viblivion `130–310`), and its speed doesn't drop with concurrency (median `41.7` fps alone, `41–49` at 2–11 concurrent), so more parallel Retail captures should scale almost linearly

## Evidence & References

[cli.py:684-718,911,951-985](../../../src/vibqa/cli.py#L684-L718), [worker.py:311-380](../../../src/vibqa/worker.py#L311-L380)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- ~~**H-27 (`P1`): Parallel Utilization & Scheduling — Host Mostly Idle**~~ — **RESOLVED IN `viblivion-qa`**:
  - **Evidence (DB `runs` table, windows of runs separated by gaps of `<= 90s`, since 2026-12-05):** 7 of 14 bulk windows peaked at **1** concurrent viblivion instance, for example `12-05 20:30` (21 runs), `12-06 05:01` (51 runs, `577s`) and `12-06 23:46`. The `12-07 00:21` batch ran 74 viblivion runs in `1979s` at an average of `1.1` concurrent, and `12-06 23:02` ran 57 at `1.2`. Sweeps run at their configured width: `12-06 21:18` averaged `4.5/6`, and `12-07 06:43` averaged `3.3/4` (default width).
  - **Host:** `i9-13900KF` (WMI reports `24` cores / `24` logical processors), `63.8 GB` RAM, `RTX 4090`, 4 NVMe SSDs.
  - **Causes in code:**
    1. The web queue is serial: `run_worker_loop` claims and executes one job at a time ([worker.py:365-380](../../../src/vibqa/worker.py#L365-L380)).
    2. `vibqa sweep` defaults are fixed (`--parallel-retail 4`, `--parallel-viblivion 4`; [cli.py:1306-1319](../../../src/vibqa/cli.py#L1306-L1319)) rather than sized to the host.
    3. Scenarios are sorted by `exit_frame` ascending ([cli.py:718](../../../src/vibqa/cli.py#L718)), so the longest jobs (`s_wave2_magic_vampire_shrine` at `66–94s` for viblivion, `s_script_actor_queries` at `425s` for Retail) start last and leave a single-instance tail.
    4. `compare_runs` executes inside the viblivion worker thread ([cli.py:911](../../../src/vibqa/cli.py#L911)), holding a game slot idle during comparison and sharing the Python GIL with every other in-process comparison.
  - **Retail is the slowest stage:** Retail captures run at `~35–52` real fps (median `41.7` alone, `41–49` at 2–11 concurrent, with no measurable slowdown under load), versus viblivion at `130–310` real frames/s. Raising Retail parallelism should therefore scale almost linearly.
  - **Done (2026-12-07):**
    1. **Longest first:** `sweep` and `compare-builds` now order scenarios by `exit_frame` descending ([cli.py](../../../src/vibqa/cli.py) `scenarios.sort(...)`), so the long scenarios no longer finish last on a single instance.
    2. **Comparisons off the viblivion slot:** `sweep` submits each comparison to a separate `ProcessPoolExecutor` (`_sweep_compare_job`, new `--parallel-compare`, default `max(2, ceil(parallel_viblivion/2))`) and the slot starts its next game immediately. Before, a slot sat idle a median `4.5–9.0s` (p90 `15–17s`) between runs (`12-07 06:43`, `12-06 21:18` sweeps). A comparison costs `4.9–7.8s` with CPU equal to wall time (`s_fight` `R#484/V#1022`, `s_wave2_magic_vampire_shrine` `R#750/V#1076`). On a scratch DB copy, 4 comparisons took `28.5s` serial, `12.7s` in 4 threads and `10.7s` in 4 processes, with identical headlines (`78.84` / `65.19`).
    3. **Comparison failures recorded:** a comparison exception is now recorded as `status=compare_exception` for that scenario. Previously it propagated out of `v_fut.result()` and aborted the whole sweep.
    4. **`compare-builds`:** direct A-vs-B reports are now computed concurrently (`--parallel` threads) instead of one at a time (`208s` for 63 in the `b16` vs `b18` report).
    5. **Tests:** `test_sweep_longest_first_and_compare_off_the_viblivion_slot` (order, slot release with one viblivion slot, `compare_exception`) and `test_sweep_compare_job_runs_in_a_spawned_process` (the job pickles).
    6. **Default widths sized to the host:** the `--shim` viblivion default is now `8` (was `4`), from the `H-28` benchmark.
    7. **Multiple queue workers:** `vibqa serve --workers N` keeps N worker processes, which share the queue through the atomic `BEGIN IMMEDIATE` claim.
       - **Bug fixed:** `recover_orphaned_jobs` used to fail *every* `running` job whenever any worker started, so a second worker would have killed the first worker's in-flight jobs. It now fails only jobs whose worker has no non-stopped heartbeat within `30s`, or whose pid is the starting process's own.
       - **Status:** `get_worker_status()` now also returns `workers`, `online_count` and `running_job_ids`. The worker pill shows "N workers · M busy".
       - **Test:** `test_multiple_workers_share_queue_without_orphaning_each_other`.
  - **Verified live (2026-12-07):** two 8-scenario sweeps at the new defaults (`4 Retail / 8 vib / 4 compare`) finished `8/8` in `30s` and `36s`, with every result recorded through the process-pool comparisons.
