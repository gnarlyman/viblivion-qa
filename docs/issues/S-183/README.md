# S-183: Off-by-one `<= CRIME_TYPE_COUNT` bounds check in `ProcessLists` crime lookups causes OOB type-confusion crash

| Field | Value |
|---|---|
| **ID** | `S-183` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — `vib_run_23` (`exit=0`, `frames_run=600`): console compiler rejected literal `6` (`Invalid crime type '6' for parameter Crime Type. Crime type must be a numeric value from 0-5.`); requires compiled `.esp` `SCTD` script. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::GlobalCrimeListArray` (`src/Oblivion/AI/ProcessLists.h:395-396`) has 6 elements (`0..5`, `TESPackage::CRIME_TYPE_COUNT == 6`), immediately followed in `ProcessLists` memory layout by `BSSimpleList<NiPointer<BSTempEffect>> GlobalTempEffectList`. `ProcessLists::IsCrimeinGlobalCrimeList` (`src/Oblivion/AI/ProcessLists.cpp:2675`), both `GetCrimeinGlobalCrimeList` overloads (`:1431, :1453`), and `GetNumberofCrimes` (`:2208`) check `aeType <= 6` instead of `aeType < TESPackage::CRIME_TYPE_COUNT` (while `GetCrimeIndex` at `:660` and `GetCrimeByIndex` at `:679` omit bounds checks altogether).

`Script::GetCrimeKnownFunction` (`src/TESShared/TESScriptFunctions.cpp:7141-7152`) passes an unchecked `SInt16` crime type (`src/TESShared/TESScript.cpp:1780`) directly to `IsCrimeinGlobalCrimeList`. When `aeType == 6` and `GlobalTempEffectList` is non-empty, `GlobalCrimeListArray[6]` aliases `GlobalTempEffectList.m_item` (`BSTempEffect*`), reading its `.rdata` vtable pointer at `+0x00` as `Crime*` and its `NiRefObject::m_uiRefCount` / `fLifetime` bytes at `+0x08` as `m_pkNext`, faulting on iteration 2.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/ProcessLists.h:395-396`):** A weapon decal or spell hit populates `GlobalTempEffectList.m_item` with a live `BSTempEffect*`.
- **T1 (`src/TESShared/TESScript.cpp:1780`, `src/TESShared/TESScriptFunctions.cpp:7150`):** `GetCrimeKnown` passes `iCrime = 6` to `IsCrimeinGlobalCrimeList`.
- **T2 (`src/Oblivion/AI/ProcessLists.cpp:2675-2683`):** `aeType <= 6` passes; `GlobalCrimeListArray[6]` loads `BSTempEffect*`, reading `__vfptr` as `Crime*` and `+0x08` (`m_uiRefCount` / `fLifetime`) as `m_pkNext`.
- **T3 (`src/Oblivion/AI/ProcessLists.cpp:2680`):** Iteration 2 dereferences the corrupted `m_pkNext` address (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1`, load any game, and hit a wall/surface with a weapon to create a live `BSTempEffect` decal.
2. Run `player.GetCrimeKnown 6 player player` (or OBSE variable evaluation / minimal `.esp` `SCTD` script calling `GetCrimeKnown` with `SInt16 = 6`).
3. **Oracle:** Immediate `0xC0000005` read AV in `ProcessLists::IsCrimeinGlobalCrimeList`.

## Proposed Fix & Ripple Surface
- Change `<= 6` / `<= TESPackage::CRIME_TYPE_COUNT` to `< TESPackage::CRIME_TYPE_COUNT` in `IsCrimeinGlobalCrimeList`, both `GetCrimeinGlobalCrimeList` overloads, and `GetNumberofCrimes`, and add `aeType >= 0 && aeType < TESPackage::CRIME_TYPE_COUNT` bounds checks to `GetCrimeIndex` and `GetCrimeByIndex`.

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
