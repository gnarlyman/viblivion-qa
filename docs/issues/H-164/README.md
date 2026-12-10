# ~~H-164: `s_wave3_particles_magic_effects`: an NPC's Placement in LeyawiinBlackwoodTreeRoom Varies With AI Off~~

| Field | Value |
|---|---|
| **ID** | `H-164` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave3_particles_magic_effects`: an NPC's Placement in LeyawiinBlackwoodTreeRoom Varies With AI Off |
| **Status** | ~~**FIXED (QA)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

15 of 23 viblivion runs show a green-robed NPC with a torch by the left pipe at f9264/f9447, in four distinct spots; absent in Retail R5515/R3922 and in V5596 (pass 1). Costs about 8 pp on 2 shots (96–97 vs 88–89). Fix: find the ref with a console click in one run, then `prid <id>` / `disable` right after the `coc`. **Fixed (2026-12-08):** the NPC is ACHR `000b166f` (cell 0x3B1E5); its end-save position predicts the miss in every run checked. `disable` does not hide it (V#5831: the disabled flag 0x800 is set, yet it is still drawn at f9352). The script now uses `prid 000b166f` + `SetPos X 104` / `SetPos Y 323` after the coc, a spot out of view; later events are +160 frames (shots 9424/9607, exit 9667). 94.42 / 95.52 → 95.52 / 95.52 (R#5848 vs V#5904, V#5912). The disable effect is a game candidate, G-83.
