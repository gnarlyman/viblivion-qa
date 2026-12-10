# ~~H-99: QA Runner & Scripts — `s_script_actor_queries` Spawns Fought and Landed Apart~~

| Field | Value |
|---|---|
| **ID** | `H-99` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_script_actor_queries` Spawns Fought and Landed Apart |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker aea4: the hostile spawns fought and pushed the player (pc_pos off by 483 u) and landed about 230 u apart per ref (thread-timed `placeatme`, H-81 / H-88). **Fix:** `tai` after `tgm`; the three spawns pinned with `FF0008FF.SetPos` / `SetAngle` (and `FF000900`, `FF000901`) at Retail `R#3328`'s settled positions, using the ref-dot form so the later queries still run with no ref selected; 17 extra console shots (no input change). The created form IDs now match (before: Retail `FF00091D` vs viblivion `FF00091A`). **Scores:** fresh baseline `R#2271` vs `V#3314` 66.53 / 49.03 / 77.18 (old shim `V#3061` 68.52); final `R#3356` vs `V#3367` / `V#3376` **83.18 / 83.17** (visual 82.3, state 77.23). What remains: G-64 (end shot f17559 scores 19.5 after `PushActorAway`) and G-65 (HUD message queue one message behind).
