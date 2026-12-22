# S-190: `Character::TrespassAlarm` and `ProcessLists::AddtoGlobalCrimeList` delete live `GlobalCrimeListArray` `Crime*` without unlinking (`aiCrime != -1`)

| Field | Value |
|---|---|
| **ID** | `S-190` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
When `MiddleHighProcess.cpp:4195` re-alarms an existing trespass crime (`aiCrime != -1` while `!pcrime->GetGuardResponding()`), `Character::TrespassAlarm` (`src/Oblivion/AI/Character.cpp:1217`) fetches the live `Crime*` from `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]` via read-only `GetCrimeinGlobalCrimeList`. Every exit path in `TrespassAlarm` then deletes `pcrime` without unlinking it from `GlobalCrimeListArray`: the success path (`pcrime->GetRefCount() != 0`, `:1282`) calls `ProcessLists::AddtoGlobalCrimeList(pcrime)` (`src/Oblivion/AI/ProcessLists.cpp:2648-2649`), which sees `IsInList(apCrime) == true` and executes `else delete apCrime;` followed immediately by UAF read `return pcrime->GetCrimeNumber();` (`:1284`), while all three abort exits (`:1229, :1239, :1293`) execute `delete pprevcrime;` (`pprevcrime == pcrime`) leaving a dangling `Crime*` in `GlobalCrimeListArray` for `MiddleHighProcess`, `GetSaveSize`, and `Revert`.

## Chronological Witness (`T0..T5`)
- **T0 (`src/Oblivion/AI/MiddleHighProcess.cpp:4198`):** Guard `TrespassPackage` warning expires (`iCrimeNumber == -1`) and calls `TrespassAlarm(..., -1)`.
- **T1 (`src/Oblivion/AI/Character.cpp:1215, 1282`):** `pcrime` is linked into `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]` with `GetRefCount() > 0` and `GetGuardResponding() == false`.
- **T2 (`src/Oblivion/AI/MiddleHighProcess.cpp:4191-4195`):** Next AI tick sees `iCrimeNumber != -1` and `!pcrime->GetGuardResponding()`, calling `TrespassAlarm(..., iCrimeNumber)`.
- **T3 (`src/Oblivion/AI/Character.cpp:1217`):** `GetCrimeinGlobalCrimeList` returns `pcrime` without unlinking.
- **T4 (`src/Oblivion/AI/ProcessLists.cpp:2649` & `src/Oblivion/AI/Character.cpp:1229, 1239, 1284, 1293`):** `pcrime` is deleted while still linked in `GlobalCrimeListArray`, immediately reading freed `pcrime->GetCrimeNumber()` at `:1284`.
- **T5 (`src/Oblivion/AI/ProcessLists.cpp:1264, 1295`):** Next AI tick, `GetSaveSize`, or `Revert` faults or double-frees the dangling `Crime*`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1`, enter a private owned interior with a civilian witness and guard, set `setgs iNumberGuardsCrimeResponse 0` and `set gamehour to 2`, and let the guard's trespass warning expire across two AI ticks (followed by `save`/`load` if an abort branch executes).
- **Confirming Oracle:** `0xC0000005` AV at `Character.cpp:1284` or `ProcessLists` `GlobalCrimeListArray` traversal.
- **Falsifying Oracle:** 10/10 runs entering `MiddleHighProcess.cpp:4195` + `save`/`load` without crash.

## Proposed Fix & Ripple Surface
- In `ProcessLists::AddtoGlobalCrimeList` (`ProcessLists.cpp:2646-2649`), do **not** `delete apCrime` when `pGlobalCrimeList->IsInList(apCrime)` is true (no-op instead, since the pointer is already owned by `pGlobalCrimeList`).
- In `Character::TrespassAlarm` abort exits (`:1225-1230, :1235-1240, :1289-1294`), only delete `pcrime` if `aiCrime == -1` (unlinked) or after verifying `!pcrime->GetRefCount()` and unlinking `pcrime` from `GlobalCrimeListArray[CRIME_TYPE_TRESPASS]`.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6a-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
