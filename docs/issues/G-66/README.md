# G-66: Player Death Ragdoll Comes to Rest in a Different Place, the Same on Every Run of Each Engine

| Field | Value |
|---|---|
| **ID** | `G-66` |
| **Domain** | Game Issue (candidate) / Havok 64-bit (ragdoll) or random death animation |
| **Category / Title** | Player Death Ragdoll Comes to Rest in a Different Place, the Same on Every Run of Each Engine |
| **Status** | **OPEN — candidate, cause unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `s_death_load`, the player's body rests at (−3.6, −165.6, −66.1) on Retail (`R#3362` / `R#3379` / `R#3387`) and at (−2.1, −165.4, −67.1) on viblivion (`V#3372` / `V#3384` / `V#3395`). In `s_save_load_menus`, Retail keeps sliding about 40 frames longer and rests at (1783.9, 2142.6, 7019.2) vs viblivion (1777.1, 2147.8, 7020.0) (`R#3380` vs `V#3385`). The death-camera shots stay low as a result: `f2280` / `f2420` about 70%, `f9782` about 20%. Each engine is consistent with itself, which points to a deterministic physics difference or a death-animation pick drawn from a different RNG order (G-43). Next step: a probe that kills the player with `player.kill` on open flat ground with AI off, plus a breakpoint on the death-animation choice. **Bisect (2026-12-08, worker a5f2; build 39 = plain `main` 16ea3e9, 40 = PR #47 only, 53 = all PRs):** `main`. `s_save_load_menus`: Retail rests at (1783.92, 2142.61, 7019.23) in 3 of 3 goldens (`R#3380` / `3386` / `3402`); builds 39 and 40 rest at (1778.38, 2143.23, 7019.77) (`V#3469` / `V#3478`); build 53 runs vary by about 1.5 u. `s_death_load` is not a clean test on b39/b40: they drift 2.5 u during the wolf punches (world frames 1028–1113, score 84.54), which some PR in build 53 other than #47 fixes (91.2); not identified. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** Gap shrank to 0.45 u (`s_death_load`, was 1.8) and 2.76 u (`s_save_load_menus`, was 7.1), identical in both passes. Still differs.
