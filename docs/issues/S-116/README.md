## Classification
- **Domain:** Game Issue — Vanilla AI Package OOB pointer-table read (`PB-004`, `PB-012`: `BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`; x64 8-byte stride amplification)
- **Severity:** HIGH
- **Upstream PR Relation:** NONE

## Root Cause
`TESPackage::Load` (`src/TESShared/Package.cpp:481-497`) reads signed `char cPackType` (`-128..127`) from 4- or 8-byte `PKDT` subrecords and stores it unvalidated in `SetPackType` (`:815`). Ten live runtime sites (`PackageList.cpp:207`, `Actor.cpp:10831`, `HighProcess.cpp:8455`, etc.) index `char* PackageTypeNames[33]` (`Package.cpp:231`) directly with `(SInt8)GetPackType()`. On 64-bit (`Oblivion64.exe`), any value `< 0` (including `-1` / `PTYPE_NONE`) or `>= 33` reads 8 bytes from `[-1024, -8]` or `[+264, +1016]` outside `PackageTypeNames` and passes the resulting garbage 64-bit value to `sprintf("%s")` / UI debug text, causing `0xC0000005` (`STATUS_ACCESS_VIOLATION`) or arbitrary `.data` memory disclosure.

## Standalone Reproduction (`Oblivion64.exe`)
1. Enable a minimal `.esp` defining a `PACK` record (`01000800`) whose 8-byte `PKDT` sets an out-of-range `cPackType` (e.g. `0x7F` / `127` or an OOB offset hitting non-zero non-pointer `.data`).
2. Launch `Oblivion64.exe`, open console, run `coc TestingHall`, click an NPC so it is the console target, and run `AddScriptPackage 01000800` + `evp` (or `sdt 1` + `tdt`).
3. Observe OOB pointer dereference (`0xC0000005`) when formatting `PackageTypeNames[GetPackType()]`.

## Ripple Targets
- `src/TESShared/Package.cpp:231, 481-497, 785-816`
- All 10 live `PackageTypeNames[...]` indexing sites (`PackageList.cpp:207`, `Actor.cpp:10831`, `HighProcess.cpp:8455`, etc. — route through a bounds-checked accessor covering both `< 0` and `>= 33`)

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-08` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
