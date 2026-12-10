# ~~H-159: Loading-Screen Shots Still Capture the Random Loading Tip~~

| Field | Value |
|---|---|
| **ID** | `H-159` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | Loading-Screen Shots Still Capture the Random Loading Tip |
| **Status** | ~~**FIXED (QA)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`s_guard_arrest_jail` f2060 18.49 / f2160 18.28 (different random tips, Retail "Porphyric Hemophilia…" vs viblivion "A Journeyman of Sneak…"; Retail's load and fade also longer, H-65) and `s_door_exit` f1393 43.78 (H-68 kept script shot 1200 to show the H-47 load timing, but both engines now show the loading screen there, so only the tip differs). Fix: drop script shots 1867/1967 (jail) and 1200 (door). Estimated: jail visual 91.11 → 98.03 (headline ≈ 95.52 → 98.96); door visual 91.53 → 94.71 (≈ 95.73 → 97.31). **Fixed (2026-12-08):** the loading-tip shots were dropped from `index.json` (jail 1867/1967, door 1200); the scripts are unchanged. Jail 95.52 → 96.14 / 98.20 (R#5816 vs V#5833, V#5842; V#5833's lower pass is the G-43 greeting roll). Door 95.73 → 97.32 / 97.32 (R#5820 vs V#5835, V#5844).
