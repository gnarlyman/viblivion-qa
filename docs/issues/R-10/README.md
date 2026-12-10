# ~~R-10 (`P1-2b`): `--shim` UCRT `GetSystemTimePreciseAsFileTime` RNG Bypass~~

| Field | Value |
|---|---|
| **ID** | `R-10` |
| **Domain** | ~~Non-Issue / Resolved~~ |
| **Category / Title** | - |
| **Status** | **FIXED / NON-ISSUE** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**R-10 (`P1-2b`): `--shim` UCRT `GetSystemTimePreciseAsFileTime` RNG Bypass**~~ — **RESOLVED IN `viblivion-qa` (`vib_sdl2_shim.cpp` `GetProcAddress` Hook)** — Verified in [Session `92f2a2e4`](conversation://92f2a2e4-c684-42c1-8ec8-3532dd5109ee) (`GPA=1` in `shim.log`, restored deterministic `srand(time(0))` under `--shim`).
