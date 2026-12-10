# G-44: AI / Detection — Placed Bandit Faces and Approaches the Player after Dispel on viblivion; Retail's Walks Away (`s_magic_resist_reflect_chameleon_dispel`)

| Field | Value |
|---|---|
| **ID** | `G-44` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | AI / Detection — Placed Bandit Faces and Approaches the Player after Dispel on viblivion; Retail's Walks Away (`s_magic_resist_reflect_chameleon_dispel`) |
| **Status** | **OPEN — consistent across builds 13–53; cause unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w13: shot `f5087` (`magic_after_dispel`): all 4 Retail goldens (`R#518`, `R#624`, `R#2120`, `R#2393`, byte-identical shots) show the placed Bandit mid-distance with its back to the player; `V#2888` (b53) and every earlier-build run checked (`V#519`, `V#989`, `V#1661`, `V#2183`; 13 of 14 b16 runs byte-identical) show it close, facing the player, weapon raised. Only `V#2665` (b37, single run) matches Retail; that run is why b37 scored 90.94 vs b53 86.30, so it is not a b53 regression. End saves split the same way: `V#2888` has the player pushed ~34 u and an extra INFO `0x000C4545` (probably a Bandit combat line); last created ref `0xff000901` vs `0xff0008ff` in Retail/`V#2665`. Possibly tied to Chameleon/Ring of Shadows at the spawn (G-41), unproven. Also (low confidence on cause): at `f3523`, 84 frames after console `player.cast` Silence/Weakness on the player, Retail shows ~9 purple ring particles in identical positions in all 4 goldens, viblivion exactly 1 on builds 13–53 — fits a later effect-shader start (G-36) or fewer emitted particles. Next: b53 ×2 and b37 ×2 runs; probe `s_chameleon_detection`. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** Still reproduces, identical in both passes (`s_gre_g44_dispel_old` R#4985/V#5019, R#5103/V#5166). At f5087 the Retail bandit has its back turned at mid-distance and ends at (−11.47, 12.97); the viblivion bandit is close, facing, axe raised, and ends at (−119.59, −62.02). Ring particles at f3523: Retail about 8–9, viblivion 2–3.
