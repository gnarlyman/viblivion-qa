# G-58: Mud Crab Death Fling From the Immolation Arrow Differs but Repeats on Each Engine (`s_bow_staves` f2498)

| Field | Value |
|---|---|
| **ID** | `G-58` |
| **Domain** | Game Issue (candidate) / Havok 64-bit |
| **Category / Title** | Mud Crab Death Fling From the Immolation Arrow Differs but Repeats on Each Engine (`s_bow_staves` f2498) |
| **Status** | **OPEN — cause unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a993, pinned script: the explosion throws the crab on both engines, but the pose and path differ (f02498 scene 48%). End positions: Retail (-59.43, 62.17, -69.66), viblivion (-62.39, 23.28, -73.22), 39 u apart; each engine is repeatable (`R#3250`, `V#3254` / `V#3256`). Could be x87 vs SSE2 float drift amplified by Havok (Non-Issue) or a real impulse difference. Next step: compare how the ragdoll impulse is applied at the arrow hit. **Bisect (2026-12-08, worker a5f2; build 39 = plain `main` 16ea3e9, 40 = PR #47 only, 53 = all PRs):** `main`. Crab `FF0008FD` rests at (−62.4, 23.3, −73.2) on build 39 (`V#3470`) and build 53 (`V#3254` / `3256`), and at (−62.2, 23.4) on build 40 (`V#3477`), vs Retail (−59.4, 62.2, −69.7) (`R#3250`). PR #47 moves it by only 0.2 u. Whether this is precision or a real difference is still unproven. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** Still reproduces in both passes: crab `FF0008FD` ends at Retail (−59.43, 62.17, −69.66) vs viblivion (−57.20, 24.92, −73.85); the f2498 pose differs. **2026-12-08:** the G-54 air-gain fix leaves the crab `FF0008FD` at (−57.20, 24.92, −73.85), the same as build 63, vs Retail (−59.43, 62.17, −69.66) (V#5519 vs V#5520) (scratch DB `scratchpad\g54c\root`; build 76 = air-gain fix, same exe as scratch build 73; scratch run IDs clash with real-DB IDs); not the air-gain line.
