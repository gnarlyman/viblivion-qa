# ~~H-94: QA Runner & Scripts — `s_fight` Wolf Landed and Roamed Differently on Each Engine~~

| Field | Value |
|---|---|
| **ID** | `H-94` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_fight` Wolf Landed and Roamed Differently on Each Engine |
| **Status** | ~~**FIXED (scenario script); trade-off: the wolf no longer fights back**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a12a: each side is repeatable (Retail `R#484` / `R#2155` / `R#2384`; viblivion `V#3041` / `V#3108` / `V#3312`), but they play out two different fights. The wolf stood 171 u from the player on Retail vs 181 u on viblivion at the first `face`; shots from f1493 scored 33–66%, and the player was pushed up to 31 u. Inferred cause: the `placeatme` landing spot follows thread timing (H-65 addendum), and AI choices follow RNG order (G-43). **Fix:** `tai` (nothing selected), then `placeatme`, then a pin; punches and faces kept (+226). Added an end probe (Health, Fatigue, GetPos, Aggression, console shot f2448); the console is closed before the end save (H-90); exit 2518. **Scores:** before `R#2155` vs `V#3312` 79.19 / 73.35 / 78.62; after `R#3327` vs `V#3330` / `V#3348` **97.50 / 95.06 / 99.92**, identical screenshots. What remains: knockback position (G-61), and the save hard gate on Hand To Hand skill use (G-63). **Addendum (2026-12-08, worker ab39):** the pinned `s_fight` wolf is never in view; golden `R#3327` f1702 shows only hands. Add `mouse_move 0 110` before the first `face`, as in `s_wolf_death` (H-96), and recapture.
