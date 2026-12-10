# ~~G-59: 1 px Vertical Camera Offset During First-Person Staff Casts (`s_bow_staves` f4372–f5558)~~

| Field | Value |
|---|---|
| **ID** | `G-59` |
| **Domain** | Game Issue (candidate) / Animation / camera timing |
| **Category / Title** | 1 px Vertical Camera Offset During First-Person Staff Casts (`s_bow_staves` f4372–f5558) |
| **Status** | ~~**NON-ISSUE (game) → Harness H-109**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a993: measured on the static wall and ceiling band, the best match is dy=+1 at f4372 and dy=-1 at f4784 (shots score 58–78%). Static shots before and after line up at 0 px. Likely a one-frame phase difference in the cast animation's camera bob; `FF000908` is also turned 0.18 rad differently after the staff effects (2.77 vs 2.95). To settle, log first-person camera pitch and height per frame on both engines. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** dy = 0 on every shot (`s_bow_staves` V#4970/V#5079); `--no-retail-clock` V#5180 brings back the ±1 px at f4372/4397/4759/4784.
