# H-171: `s_wave2_crime_combat_havok`'s `guard_arrest_pay_gold_choices` Shot Never Shows Dialogue

| Field | Value |
|---|---|
| **ID** | `H-171` |
| **Domain** | Harness / QA Runner & Scripts (scenario intent) |
| **Category / Title** | `s_wave2_crime_combat_havok`'s `guard_arrest_pay_gold_choices` Shot Never Shows Dialogue |
| **Status** | **OPEN — low** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

AI is off (`tai` at script 4534) and the clicks at 4861–5033 are punches, so on every engine the shot shows a punch, not the arrest dialogue its name says it tests. Fix: either turn AI back on and talk to the guard, or rename the shot.
