# G-75: Build 69 (G-74 test, instrumented) Crashed 4 Times in 284 Harness Runs

| Field | Value |
|---|---|
| **ID** | `G-75` |
| **Domain** | Game Issue (`viblivion`) / Stability — candidate |
| **Category / Title** | Build 69 (G-74 test, instrumented) Crashed 4 Times in 284 Harness Runs |
| **Status** | **OPEN — unattributed** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Seen in the H-134 build 69 sweep: 3× `0xC0000374` (heap corruption) at frame 0 before the first present, no stack (B pass 1 V#5142 `s_keep_leyawiin`, V#5146 `s_wolf_death`; A pass 2 V#5273 `s_books_scrolls`), and 1× `0xC0000409` at frame 715 during a door-transition load (B pass 2 V#5366 `s_door_exit`). All four reran clean. Build 53 had 0 crashes in 132 runs on the same harness. Not attributed: build 69 is an instrumented build and the sample is small. Next: check build 63 / v0.0.4 crash rates in the DB, and get a dump (WER LocalDumps) for the frame-0 heap corruption. **DB failed-run rate (all time, viblivion runs):** build 53 12 / 1487 (0.8%), build 63 2 / 430 (0.5%), build 69 4 / 308 (1.3%). The difference is not significant at these counts, so G-74 is not implicated; the open item is the frame-0 heap corruption itself (needs a dump). **2026-12-08:** V#6107 (build 63, `s_wave2_magic_vampire_shrine`) exited 0xC0000374 (heap corruption) at the main menu with 0 frames; dump `E:\ViblivionQA\dumps\Oblivion64.exe.8784.dmp`. The immediate rerun V#6108 was fine. Not yet analysed.
