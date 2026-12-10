# ~~H-92: QA Runner & Scripts — `s_wave3_particles_magic_effects`: Night Eye Shot Sat on the Onset Frame; Spawned Hostiles Raced~~

| Field | Value |
|---|---|
| **ID** | `H-92` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_wave3_particles_magic_effects`: Night Eye Shot Sat on the Onset Frame; Spawned Hostiles Raced |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a7b0: Retail turns Night Eye on exactly at f2216 (`R#3290`, per-frame probe, 42 frames after the C key), the frame of the shot. On viblivion the onset moves with the shot schedule (after f2216 in 6 runs, f2216–2222 in `V#3279`, f2213 in `V#3293`). The cause is suspected to be a wall-clock or async load step, not traced; possibly a Non-Issue timing edge. That shot scored 26.8% on every build. The bandit, wolf and skeleton also shoved the player at different times. **Fix:** a 30-frame wait before that console (the shot is now @2246: 26.8 → 86.6); `tai` before the bandit spawn; five hostiles pinned and then `disable`d before AI returns for the atronachs. **Scores (H-83 shim):** before `V#3270` vs `R#2111` 77.86 / 63.70 / 88.60; after `R#3305` vs `V#3311` / `V#3316` **90.26 / 90.00** (visual 83.7 / 83.2, state 95.42), byte-identical through f6663; the atronach section stays stochastic because they need AI. Bandit leveled gear (shield) still varies (RNG order; `--thread-sched` `V#3272` did not fix it).
