# S-173: ProcessEscort / ProcessEscortOneHour deletes escorted target's pRunOncePackage while only clearing pCurrentPackage

| Field | Value |
|---|---|
| **ID** | `S-173` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MiddleHighProcess::GetPackageThatIsRunning()` (`src/Oblivion/AI/MiddleHighProcess.cpp:567-572`) returns `this->pRunOncePackage` whenever non-null, shadowing `pCurrentPackage`. In `MiddleHighProcess::ProcessEscort` (`:2388-2401`), `MiddleHighProcess::ProcessEscortOneHour` (`:6200-6215`), and `HighProcess` (`src/Oblivion/AI/HighProcess.cpp:6628-6636`), escort arrival executes `delete pact->GetCurrentAIProcess()->GetPackageThatIsRunning()` and then zeroes `pact->GetCurrentAIProcess()->pCurrentPackage = 0` without clearing `pRunOncePackage` (and without null-checking `GetCurrentAIProcess()`). Whenever the escorted target holds a created `pRunOncePackage`, `pRunOncePackage` is left dangling (and `pCurrentPackage` leaks), causing a deterministic UAF or double-free on the next AI tick, `SaveGame`, `SetRunOncePackage`, or `~MiddleHighProcess`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/LowProcess.cpp:1819-1855`):** `CreateFollowforEscort` assigns a created `PTYPE_FOLLOW` package to target `T`'s `pCurrentPackage`.
- **T1 (`src/Oblivion/AI/Actor.cpp:1619`):** `T` enters a created `pRunOncePackage` (`GetIsCreated() == true`, e.g., `InitiateGetUpPackage` after knockdown).
- **T2 (`src/Oblivion/AI/MiddleHighProcess.cpp:2394-2395, 6208-6209` / `HighProcess.cpp:6634-6635`):** Escort arrival deletes `GetPackageThatIsRunning()` (`T->pRunOncePackage`) and zeroes `T->pCurrentPackage = 0`.
- **T3 (`src/Oblivion/AI/MiddleHighProcess.cpp:5171, 1891, 1108, 5405`):** Next tick, `save`, `SetRunOncePackage`, or destructor dereferences/double-deletes `T->pRunOncePackage` -> `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` with escort NPC `E` escorting target NPC `T` to an `XMarker`.
- **Repro:** `coc` to the test cell, knock `T` down near arrival via `E.PushActorAway T 5` so `T` runs `InitiateGetUpPackage` (`pRunOncePackage`) as `E` arrives, then tick and `save`.
- **Pass/Fail Oracle:** Confirm `0xC0000005` UAF on `pRunOncePackage`; falsified if 10/10 runs survive subsequent ticks and `save` cleanly.

## Proposed Fix & Ripple Surface
- Null-check `BaseProcess* pProc = pact->GetCurrentAIProcess()`, inspect/delete the intended created follow `pCurrentPackage` (restoring `EndInterruptPackage` state) rather than blindly deleting `GetPackageThatIsRunning()`, or clear `SetRunOncePackage(0)` explicitly when tearing down a created run-once package across `MiddleHighProcess.cpp:2388-2401, 6200-6215` and `HighProcess.cpp:6628-6636` (plus `HighProcess` escort-one-hour).

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Consolidated with `PKT-w81c4hpb-02` (covers both `MiddleHighProcess::ProcessEscort`/`ProcessEscortOneHour` and `HighProcess::ProcessEscort:6634-6635`/`ProcessEscortOneHour:7760-7761`).
