## Classification
- **Domain:** Game Issue — Vanilla AI Package null-pointer dereference (`PB-012`: `RAW_PTR_LIFETIME`, `SAVELOAD_SYMMETRY`)
- **Severity:** HIGH
- **Upstream PR Relation:** NONE

## Root Cause
In `src/TESShared/Package.cpp:1275-1303`, `TESPackage::IsTargetAnActor()` guards `pTarget->GetTargReference()` for `nullptr` in `case PTT_REFERENCE:` (`:1283`), but in `case PTT_OBJECT:` (`:1287-1289`) unconditionally calls `pTarget->GetTargObject()->GetFormType()`. Both `PackageTarget::InitItem` (`PackageTarget.cpp:144-157`, when `PTDT.iFormID` is `0` or unresolved) and `PackageTarget::InitLoadGame` (`PackageTarget.cpp:299-307`, when a savegame's target base form came from a disabled plugin) leave `eTargType == PTT_OBJECT` with `pObject == nullptr`. `HighProcess.cpp:3818`, `MiddleHighProcess.cpp:3583`, and `LowProcess.cpp:2723` call `IsTargetAnActor()` without pre-checking `GetTargObject()`, crashing with `0xC0000005`.

## Standalone Reproduction (`Oblivion64.exe`)
1. Enable a minimal `.esp` defining a `PACK` record (`01000800`) with `PKDT.cPackType = 1` (Follow) and `PTDT` (`eTargType = 1` [`PTT_OBJECT`], `iFormID = 0`).
2. Launch `Oblivion64.exe`, open console, run `coc TestingHall`, select any NPC, and execute `AddScriptPackage 01000800`.
3. Observe `0xC0000005` (`STATUS_ACCESS_VIOLATION`) at `src/TESShared/Package.cpp:1289`.

## Ripple Targets
- `src/TESShared/Package.cpp:1287-1292` (`TESPackage::IsTargetAnActor`)
- Other `PackageTarget::GetTargObject()` callers across `Package.cpp` and AI process/procedure files

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-06` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
