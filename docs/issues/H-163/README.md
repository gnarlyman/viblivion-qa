# ~~H-163: `s_wave2_magic_vampire_shrine` f6091: Vamp Chow Wakes Before the Post-Bed Shot~~

| Field | Value |
|---|---|
| **ID** | `H-163` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave2_magic_vampire_shrine` f6091: Vamp Chow Wakes Before the Post-Bed Shot |
| **Status** | ~~**FIXED (QA) — two later shots to recheck**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

9 of 30 viblivion runs (V5649: 98.8 → 58.4; also V3934, V3972, V3980, V3988, V4054, V4822, V5071, V5306) show the NPC sitting up and the player's fists raised; Retail asleep. The global `tai` comes after this shot (5661). Fix: move the `tai` before `player.moveto 0003db98` and drop the later one (`scratchpad\h141rev\vampire_tai_early.diff`; update the header sentence; check Harness.log for "All AI Processing is  Off" before the moveto); needs a new golden. **Tried and reverted (2026-12-08):** an early `tai` (4976) before the moveto keeps Vamp Chow asleep (harness.log shows AI off), but the player's fists are then raised at f6091 on both engines, at different points in the raise. The shot becomes a fixed 73.96 (V#5827, V#5836 vs R#5780), where it was 98.8 in about 70% of runs before. Reverted, so golden R#5509 is current again. Next: find what raises the fists when AI is off during the bed sleep, or put `tai` between the shot and the bed activation. **Fixed differently (2026-12-08):** the fists rise because the script never sleeps: `Activate player 1` on the bed opens no sleep menu on either engine (H-181), so the follow-up clicks are fist attacks, and with Vamp Chow's AI off the fists come out of that click at different points per engine. A per-actor `prid 0003db9a` + `tai` alone still gave 73.8 (R#6052 / V#6092). Final edit: per-actor `prid 0003db9a` + `tai` after the feed shot (4990; events +106, exit 17919), and the `after_unowned_bed_sleep` shot moved to 5664, before the second click. Post-bed shot 98.82 / 98.85 with Vamp Chow asleep on both passes; headline about 87.4 / 86.9 → **87.69 / 87.72** (R#6093 vs V#6108, V#6109). Also better: f12666 71.7 / 81.4 → 79.3 / 93.6, f7197 94.9 / 97.5 → 97.5 / 96.0. Worse on both passes, against a different golden so not separable from golden variance: f18359 about 75.0 → 70.6 / 69.7 (spell particles, guard's eyes), f14314 about 90.6 → 87.6 / 87.5. Kept for the stable main shot; recheck those two shots in the next sweep. The save hard gate (about 79.8) still fails on build 63 and passes on build 81 (V#5934).
