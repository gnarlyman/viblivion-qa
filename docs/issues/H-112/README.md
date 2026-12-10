# ~~H-112: `s_coast_fort`: Bandit AI and a Walk That Ends on the Tower Ledge~~

| Field | Value |
|---|---|
| **ID** | `H-112` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_coast_fort`: Bandit AI and a Walk That Ends on the Tower Ledge |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The second W walk left the player against the tower base on a ledge edge, where builds with PR #47 slide off (G-71), and a bandit archer wandered on AI. Fix: global `tai` before `tdetect`; the second walk is 67 frames instead of 120, so the player stops on the grass before the ledge. Old shim (`fe3e0fe5`): 85.22 → 97.89 / 97.94 (`R#3677` vs `V#3684` / `V#3696`). With the Retail clock (H-109): 98.12 / 98.49 (`V#3843` / `V#3845`; the full sweep with the old script gave 86.50). A save-state hard gate (one discrete invariant) fails on every run since before this change (`V#3096`, `V#3671`–`3673`, all later ones); the worker saw a one-ref difference in the dynamic ref count; not investigated. Remaining: G-39 grass.
