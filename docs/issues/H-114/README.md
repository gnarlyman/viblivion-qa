# H-114: `s_wave4_traps_hinges_oblivion_shaders`: Wandering Guard, Weather, Warehouse Creature Contact

| Field | Value |
|---|---|
| **ID** | `H-114` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave4_traps_hinges_oblivion_shaders`: Wandering Guard, Weather, Warehouse Creature Contact |
| **Status** | **PARTLY FIXED (scenario script)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Changes: global `tai` after `tgm`; `fw 00038EEE 1` after the Weye drops (the inherited Oblivion weather `00032E15` has random lightning, inferred); `player.SetPos X 1854.85 / Y 2140.25` before the claymore is equipped. The Weye shot goes from 85.7 to 94.6–96.0. Old shim: unreliable (85.91 / 91.06 / 83.98, `R#3724` vs `V#3767` / `V#3777` / `V#3839`; the claymore shot 8293 scored 100 or 10; `pc_combat_count` 0 or 3 vs Retail's 1). Retail clock: 88.87 / 88.87, identical (`V#3842` / `V#3846`; the full sweep with the old script gave 85.04 / 86.42). Still open: the citadel fire-column and fountain particle shots score 53–79 (cause unknown).
