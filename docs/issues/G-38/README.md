# G-38: AI — Off-Screen NPCs End in Different Places After Loading the Same Save

| Field | Value |
|---|---|
| **ID** | `G-38` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | AI — Off-Screen NPCs End in Different Places After Loading the Same Save |
| **Status** | **OPEN (downgraded) — varies run to run on viblivion** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w8: a fixed set of NPCs outside the loaded area differs in the end saves with identical deltas across scenarios (e.g. `0x00017825` position delta 77116.4 in 75 of 100 build-37 comparisons, including `s_walk` and `s_look_around`; `0x0003599D` 172892.4); Retail-vs-Retail is 100%. Depends on game hour (`s_triangle_pick_distance_scaling` sets hour 12 and the engines swap cells). Either a low-process AI/schedule difference or the load path (Retail loads `weye.ess` through the main menu, viblivion through `sHarnessLoadSave`). To settle: an `s_walk` pair that saves within ~60 frames of world entry. Possibly related: H-63's consistent per-engine NPC positions. **Trigger confirmed (`29a2403` opt-out, `5253ca7` fingerprint):** `s_spawn_guard_fp` (interior only) opted out of the weather/GameHour pin, new golden `R#3167`: end-save state 96.57 → **100.0** on both viblivion runs (`V#3170`, `V#3173`), headline 98.58 / 99.19 (was 98.67). The ~28 off-screen actor diffs (`0x3461`, `0xA126`, `0xA127`, `0xBC7E`, …; worker w26) appear in scenarios whose GameHour jumps (harness `set gamehour to 12` or the script) and are absent without the jump, so the jump re-running NPC schedules is the trigger, not the save-load path. Whether viblivion's schedule evaluation after the jump differs from Retail because of a game defect is still unproven; probe `s_gamehour_jump_offscreen` in Section G. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** `s_look_around`: the same 28 actor diffs in both passes. `s_walk`: 24 diffs in pass 1, but in pass 2 (V#5097) `0x17825`, `0x3599D` and `0x3461` match Retail. Random-stream or thread-timing class.
