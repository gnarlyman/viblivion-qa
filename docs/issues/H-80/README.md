# ~~H-80: QA Runner — Guard-Heap Crash Dumps Outrun the Run Timeout and Are Not Linked~~

| Field | Value |
|---|---|
| **ID** | `H-80` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner — Guard-Heap Crash Dumps Outrun the Run Timeout and Are Not Linked |
| **Status** | ~~**FIXED (QA Runner) — verified live**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

**Fix (2026-12-08):** `crash_dumps.DumpWatch` + `viblivion_runner`: while this run's own `<exe>.<pid>.dmp` keeps growing, the run timeout is held for up to `DUMP_GRACE_S` = 600 s (WER keeps the crashed process alive while it writes). After the run, the dump is linked on a crash exit code or whenever this PID's dump was written after the run started, so a timed-out run is linked too. A stale dump from a reused PID is ignored. With a guard heap, `find_crash_dump` waits up to 600 s for the size to hold for 3 s. Tests: `tests/test_crash_dumps.py`. `V#3226` (`--guard-heap 1`, build 53) did not crash. **Live check:** `V#3228` and `V#3229` (two runs at once, `--guard-heap 1`) both crashed with `0xC0000005` and finished in 136 s and 147 s. Both are linked to complete 7.5 GB dumps (`Oblivion64.exe.20940.dmp`, `.29288.dmp`); both load in cdb and show the G-55 stack (`ImpactMixer::PlayHitSound+0x399` ← `Actor::AttackHandling`). Also fixed: crashed runs recorded `frames_run = 0` (`FPSFrames.csv` is only written at a clean exit); the final count now falls back to the shim state log (`V#3228` reached frame 9449). **Original report:** With `--guard-heap 1` the guard heap commits a page plus a guard page per allocation, so a crash dump is 7–8 GB and takes ~110 s to write. Of four `s_crime_bounty_jail_stolen_confiscation` runs that all crashed (G-55), only `V#3179`'s dump finished inside the runner's ~181 s limit; `V#3180`–`V#3182` were reported as `timeout`, and their dumps (`.10404` truncated, `.23696`, `.25768`) were never linked to the runs. Fix (QA Runner): while a guard heap is on, wait for the dump file to stop growing or write a smaller dump, and match new dumps to runs by PID.
