# Unchecked `formEnumString[69]` Indexing in `GetFormTypeName` / `TESForm::GetFormTypeString` on `.ess` Load

- **Classification:** Game Issue — Missing bounds check / OOB `.data` read (`PB-004` / `BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`)
- **Severity:** HIGH | **PR Relation:** NONE
- **Location:** `src/TESShared/TESForm.h:56-59, 160-163` (`GetFormTypeName`, `TESForm::GetFormTypeString`)

## Root Cause
`GetFormTypeName(UInt32)` and `TESForm::GetFormTypeString(UInt32)` index `FORM_ENUM_STRING formEnumString[69]` (`0..68`, `sizeof == 24` bytes on x64) with no bounds check. During `.ess` loading, `TESSaveLoadGame::LoadGame` (`TESSaveLoadGame.cpp:1714-1725`), `TESSaveLoadGame::LoadForm` (`TESSaveLoadGame.cpp:838-847`), and `SaveStats::PrintStats` (`:758`) pass an unvalidated 1-byte `cFormType` (`0..255`) straight into `TESForm::GetFormTypeString` inside the type-mismatch warning path and format the returned pointer with `%s` in `Warning` / `sprintf`, reading up to `+4,472` bytes past `formEnumString` in `.data` and dereferencing an arbitrary 8-byte word as a string pointer (`0xC0000005`).

## Standalone Reproduction (`Oblivion64.exe`)
1. Create any save (`save repro_oob`) and patch the 1-byte `cFormType` at offset `+4` of the first `LoadFormHeader` in `repro_oob.ess` to an out-of-range value in `0x45..0xFF` (e.g., `0xFF`).
2. Launch `Oblivion64.exe` and run `load repro_oob` in the console.
3. Observe `0xC0000005` crash when formatting the mismatch warning in `TESSaveLoadGame::LoadGame`.

- **Audit Unit / Packet:** `AU-1B-4-2` / `PKT-w71b42-04` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Status:** **OPEN_REPRO_DEFERRED** — 2 attempts (`vib_run_12` unloaded `0x00049d04`; `vib_run_13` `0x14` `cFormType=0xFF`, `exit=0`): likely zeroed `.data` slot past `formEnumString[69]` or silent warning sink.
