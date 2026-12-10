# H-162: Cloud Layer Offset Between Engines Is Constant Within Each Engine

| Field | Value |
|---|---|
| **ID** | `H-162` |
| **Domain** | Harness / QA Runner (sky) |
| **Category / Title** | Cloud Layer Offset Between Engines Is Constant Within Each Engine |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_oblivion_plane` sky region: Retail vs Retail ≤ 1.5, viblivion vs viblivion ≤ 1.7, viblivion vs Retail 3.0–8.0 on all 8 shots (R5561/R3252 vs V5631/V5696; `op_sky.png`); the swamp "good" outcome shows 7.7. The weather is pinned to `0x32E15` before the `coc`, so not the H-85 default roll (which still varies on viblivion: pass 1 got `0x32E15` and failed the save gate, pass 2 `0x67199` and passed). Inferred: a different total time over main-menu and load frames (H-121) scrolls `g_afCloudScroll` differently. Fix: reset the scroll at each weather pin on both engines (H-137 option 2). Related: H-145.
