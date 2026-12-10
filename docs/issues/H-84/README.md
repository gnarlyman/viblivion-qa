# ~~H-84: QA Runner & Scripts — `s_bow_staves` Was Racy: Spawned Creatures With AI On Pushed the Player~~

| Field | Value |
|---|---|
| **ID** | `H-84` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_bow_staves` Was Racy: Spawned Creatures With AI On Pushed the Player |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a993: all three Retail goldens (`R#616`, `R#2126`, `R#2366`) have identical player tracks, but about 20 viblivion runs end in different places. Two spawned creatures with AI on push the player at different times: `R#2126` slides to (-184, -206) at world 1700–1760, `V#3079` to (25, -157) at 1656–1672. Every later shot then has a different camera, so scene match falls from 97% to 10–35%. The spawn timing follows worker threads (H-81). **Fix:** `tai` before the console closes, plus `prid` / `setpos` / `setangle` pins for mud crab `FF0008FD`, Spider Daedra `FF0008FE` and `FF000908`. **Scores:** old script on the old shim `V#3079` 66.88 / 41.75; old script on the new shim `V#3259` vs `R#2126` 65.28 / 38.58 / 88.54; pinned script `V#3254` / `V#3256` vs `R#3250` **89.49 / 79.03 / 99.92**, with all 17 screenshots byte-identical between the two runs. This replaces the Section G idea `s_enchanted_arrows_static_targets`.
