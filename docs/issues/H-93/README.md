# ~~H-93: QA Runner & Scripts — `s_combat_formulas_deterministic` Froze Only the Wolf (`tai` With a Ref Selected)~~

| Field | Value |
|---|---|
| **ID** | `H-93` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_combat_formulas_deterministic` Froze Only the Wolf (`tai` With a Ref Selected) |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a12a: the script typed `prid FF0008FD`, then `tai`, which toggles only that ref ('Wolf processing is Off' in `V#3100` `Harness.log` and Retail console shot f2038). The wolf ran under AI for about 95 frames and stopped 115.53 u away on Retail (`input.log` `dist_milli=115530`, the same in `R#594`, `R#2147` and `R#2372`) vs 156.67 u on viblivion (`V#3313` `FACE dist=156.673`). From f1805 the camera heading was 3.2° off, and those shots scored about 53%. Strike formulas match (Health 18.56, then 12.81 on both). **Fix:** global `tai` right after `tgm`, plus a `prid` / `SetPos` / `SetAngle` pin (H-88 pattern); shots 800, 2032, 2107, 2265, 2435, 2739; exit 2799. **Scores (current shim):** before `R#2147` vs `V#3313` 78.67 / 61.47 / 94.11 (same as old-shim `V#3100`); after `R#3319` vs `V#3321` / `V#3324` / `V#3347` **98.26 / 96.59 / 99.90**, identical screenshots. What remains: hit-reaction pose (f2107–f2435, 93–96%), see G-61.
