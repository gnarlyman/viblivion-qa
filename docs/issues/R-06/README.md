# ~~R-06 (`P1-3`): Player `ACHR` (`0x00000014`) Save Serialization Size Mismatch & Minor Ref/Flag Deltas~~

| Field | Value |
|---|---|
| **ID** | `R-06` |
| **Domain** | ~~Non-Issue / Resolved~~ |
| **Category / Title** | - |
| **Status** | **FIXED / NON-ISSUE** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**R-06 (`P1-3`): Player `ACHR` (`0x00000014`) Save Serialization Size Mismatch & Minor Ref/Flag Deltas**~~ — **NON-ISSUE (Zero `viblivion` Bug) / RESOLVED IN `viblivion-qa` (`vib_sdl2_shim` + `state_diff.py` + `ess_diff.py`)** — Verified in [Session `c7208d38`](conversation://c7208d38-aad9-4f76-86ca-5806ee0e37f1): byte decoding proved `PlayerCharacter::SaveGame` is 100% vanilla-accurate (`3007 == 3007`, `3051 == 3051`, `3095 == 3095`); deltas came from `--shim` wall-clock OpenAL dialogue desync, missing `time(0)` hook, 1-frame loading-screen edge, and blind byte-length gating. Confirmed in sweep: `s_guard_arrest_jail` (`V#256`: `84.81%`, `df=0`), `s_guard_arrest_resist` (`V#254`: `82.02%`, `df=0`), `s_inn_roxey` (`V#257`: `90.80%`, `df=0`), `s_items_use2` (`V#273`: `91.94%`, `df=0`), `s_cell_tour` (`V#271`: `df=0`).
