# H-177: `--thread-sched` Stops the `placeatme` Archer in `s_combat_knockback_ragdoll_block` From Loading

| Field | Value |
|---|---|
| **ID** | `H-177` |
| **Domain** | Harness / QA Shim |
| **Category / Title** | `--thread-sched` Stops the `placeatme` Archer in `s_combat_knockback_ragdoll_block` From Loading |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

With `--thread-sched`, V#5863 = V#5864 (deterministic), but the archer never appears (no archer in `vib_f02610`, no hits), and only 25 sounds are created vs 73/96. The scheduler probably starves or stalls the BackgroundClone worker. Cause not investigated. The H-170 drain is the alternative way to get deterministic runs, and cannot be combined with `--thread-sched`.
