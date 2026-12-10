# ~~H-96: QA Runner & Scripts — `s_wolf_death` Wolf Raced Under AI~~

| Field | Value |
|---|---|
| **ID** | `H-96` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_wolf_death` Wolf Raced Under AI |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker ab39: the wolf landed 162.6 u away on Retail vs 174.8 u on viblivion (G-37) and attacked and pushed the player at different times. Hand To Hand skill use 2.4 vs 0.6. On viblivion only, the camera tilted at f1458–f1548 (38–60%) while the saved pitch stayed 0, seen only when the free wolf attacks; suspected hit reaction from the random roll, unproven. **Fix (H-93 / H-94 pattern):** global `tai` before `placeatme`, then a pin; `mouse_move 0 110` before `face` (otherwise the wolf is below the view); a Health probe before `killall`. The death and ragdoll still play, and the corpse pose nearly matches. **Scores:** before `R#2157` vs `V#3353` 82.71 / 72.64 / 89.69 (same as old-shim `V#3110`); after `R#3364` vs `V#3368` / `V#3370` **96.17 / 92.39 / 99.92**, 17/17 shots byte-identical; save hard gate passes; Health 13.95 on both. `R#3359` is an unused intermediate golden. What remains: punch animation phase (G-63) and knockback (G-61).
