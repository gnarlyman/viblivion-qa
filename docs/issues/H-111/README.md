# ~~H-111: `s_swamp_telepe`: Live AI Knocks the Player Down~~

| Field | Value |
|---|---|
| **ID** | `H-111` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_swamp_telepe`: Live AI Knocks the Player Down |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

A hostile actor knocks the player down mid-walk (b39 `V#3567`, 53.38). An actor-driven cyan glow also showed on every viblivion build and disappears with AI frozen; it is not a renderer issue. Fix: global `tai` before `coc TelepeExterior`. Freezing AI after the load instead leaves `pc_combat_count` 1 vs 2. **Validated (build 53):** 83.81 → 84.45 / 84.44 (`R#3602` vs `V#3613` / `V#3629`). Remaining: tree crowns and grass density (H-69).
