# ~~H-113: `s_guard_arrest_resist`: Guard Combat Moves Differ, and a Shot on the Dialogue Fade-In~~

| Field | Value |
|---|---|
| **ID** | `H-113` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_guard_arrest_resist`: Guard Combat Moves Differ, and a Shot on the Dialogue Fade-In |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The two Retail goldens (`R#2154`, `R#2386`) are pixel-identical. On viblivion the guard's combat moves differed (it attacks from the front on Retail, circles left on viblivion; G-43), and shot 1710 sat on the dialogue-close fade-in (mode 4, frames 1688–1732; scored 93 and 45 on two runs). Fix: the console opens 13 frames after the dialogue closes and a global `tai` freezes AI; shots moved 1710 → 1745 and 1800 → 1840. Trade-off: the guard stands hostile and frozen. Old shim: 87.95 → 94.23 / 94.23 (`R#3678` vs `V#3685` / `V#3697`); Retail clock: 97.34 / 97.34 (`V#3844` / `V#3847`). Remaining: the greeting line differs (G-43, shot 1290 at 51.7).
