# S-181: Negative iRunOnceProcedureIndex underflow in AddToProcedureIndexRunning and missing < 0 check in MiddleHighProcess::LoadGame cause OOB Procedure_Action read crash

| Field | Value |
|---|---|
| **ID** | `S-181` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`MiddleHighProcess::iRunOnceProcedureIndex` (`SInt32`, `src/Oblivion/AI/MiddleHighProcess.h:612`) indexes `Procedure_Action[ePROCEDURE_TYPE][GetProcedureIndexPackingRunning()]` (`MiddleHighProcess.cpp:5187`, `HighProcess.cpp:6089`, `Actor.cpp:6241`). Two bugs permit negative indices:
1. `MiddleHighProcess::LoadGame` (`MiddleHighProcess.cpp:2025-2027`) reads signed `SInt32 iRunOnceProcedureIndex` from `.ess` and checks `>= Procedure::GetProcedureCount(...)` without checking `< 0`.
2. `MiddleHighProcess::AddToProcedureIndexRunning` (`MiddleHighProcess.cpp:1137-1142`) applies `iRunOnceProcedureIndex += ainumb` when `pRunOncePackage != nullptr`, but clamps `this->iCurrentProcedureIndex < 0` instead of `this->iRunOnceProcedureIndex < 0`, while line `1147` (`(SInt32)GetProcedureIndexPackingRunning() >= irange`) fails to catch `-1`.

## Chronological Witness (`T0..Tk`)
- **T0-A (`src/Oblivion/AI/MiddleHighProcess.cpp:2025-2027`):** `LoadGame` accepts negative `SInt32 iRunOnceProcedureIndex` (e.g., `-0x20000000`) from `.ess` because `iRunOnceProcedureIndex >= count` is false.
- **T0-B (`src/Oblivion/AI/MiddleHighProcess.cpp:5319-5330, 1138-1142`):** In gameplay, a `pRunOncePackage` at step `0` executes `AddToProcedureIndexRunning(apActor, -1)` (e.g. `case 10 -> case 44` fallthrough or `ProcessActivate:2595`), leaving `iRunOnceProcedureIndex == -1`.
- **T1 (`src/Oblivion/AI/MiddleHighProcess.cpp:5187` / `HighProcess.cpp:6089`):** `Procedure_Action[index][GetProcedureIndexPackingRunning()]` reads out-of-bounds, faulting with `0xC0000005`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Path A:** Save an actor with `CHANGE_ACTOR_RUNONCE_PACKAGE`, patch `iRunOnceProcedureIndex` in `.ess` to `0xE0000000`, and `load` in `Oblivion64.exe --guard-heap 1`.
- **Path B:** Trigger a run-once Flee/Activate package hitting `AddToProcedureIndexRunning(apActor, -1)` at step `0` and step one AI frame.
- **Oracle:** `0xC0000005` OOB read AV at `Procedure_Action[index][GetProcedureIndexPackingRunning()]`.

## Proposed Fix & Ripple Surface
- Clamp `if (this->iRunOnceProcedureIndex < 0) this->iRunOnceProcedureIndex = 0;` in both `MiddleHighProcess::AddToProcedureIndexRunning` (`:1141`) and `MiddleHighProcess::LoadGame` (`:2026`).
- Verify `LowProcess::LoadGame` (`iCurrentProcedureIndex < 0`) and check `MiddleHighProcess.cpp:5319` (`case 10:` missing `break;`) against vanilla `reoblivion2` byte-match.

- **Audit Unit / Packet:** `AU-1C-5-2` / `PKT-w81c5mh-09` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
