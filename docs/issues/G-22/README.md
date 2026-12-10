# ~~G-22 (`P1`): Gamebryo Triangle-Pick Hit Distance Scaling (`NiCollisionTraversals`)~~

| Field | Value |
|---|---|
| **ID** | `G-22` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | Gamebryo Ray-Pick (`NiCollisionTraversals`) |
| **Status** | **MERGED UPSTREAM (`4b1fef9` PR #34, `b17`/`b18`/`b28` Verified)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Unintended `* kWorld.m_fScale` in 3 triangle intersection paths picked background `Test Sack` (`b16` `V#738` `48.87%`); fixed on `b17`, `b18` (`V#813`), and `b28` (`V#987` `75.71%` Head); merged upstream at `4b1fef9`

## Evidence & References

[PR #34](https://github.com/new-coke/viblivion/pull/34) (`4b1fef9`) / `b28` `V#987`

## Detailed Notes (Section A — Open Game Issues (Open Upstream PRs Tested on `new-coke/viblivion` — NOT Merged on `main`))

### G-22 (`P1`): Gamebryo Triangle-Pick Hit Distance Scaling (`NiCollisionTraversals`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Gamebryo 2.0 `NiCollision` (`NiCollisionTraversals`)*
- **Status:** **MERGED UPSTREAM ON `main` (`4b1fef9` at `2026-12-06T23:34Z`) — Verified Standalone `b17`, Stacked `b18` & `b28`** ([PR #34](https://github.com/new-coke/viblivion/pull/34), branch `bugfix/NICollisionTraversal_Scaling_Fix`; tested before upstream merge on `b17`/`b18`, retained in local `b28` `s_triangle_pick_distance_scaling` `V#987` `75.71%` Head / `82.64%` State)
- **Root Cause & Fix:** Removes spurious `* kWorld.m_fScale` in `NiCollisionTraversals::FindIntersectionsTriShapeFastPath`, `FindIntersectionsTriBasedGeom`, and `FindIntersectionsOneStripFastPath` (`NiCollisionTraversals.cpp`), restoring unmodified `pkRecord->SetDistance(fLineParam)` for world ray-picks and UI mesh hits.
- **Evidence:** In `s_triangle_pick_distance_scaling`, `b16` `V#738` picked past the foreground `Chest` (`Iron Dagger`) into the background `Test Sack` (`Iron Cuirass` at [V#738 vib_f03672.png](<artifacts_root>/artifacts/vib_run_738/vib_f03672.png)) and saved `0` files (`48.87%` Head). Standalone `b17` (`V#627`) and stacked **`b18` (`V#813`)** both pick the foreground **`Chest` (`Iron Dagger`)** matching Retail `R#621` ([V#813 vib_f03672.png](<artifacts_root>/artifacts/vib_run_813/vib_f03672.png) vs [R#621 retail_f03672.png](<artifacts_root>/golden/s_triangle_pick_distance_scaling/run_621/retail_f03672.png)), lifting `b18` **`+23.56 pp`** Head (`72.43%`), **`+58.64 pp`** State (`74.64%`), and **`+97.74 pp`** Save (`97.74%`, `df = 0`, `pc_pos` `49.14u`).
