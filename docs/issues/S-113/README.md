## Classification
- **Domain:** Game Issue — Vanilla decompilation / Mod-input unbounded `_alloca` (`PB-004`: `BUFFER_ARITHMETIC`, `MOD_LIMITS`)
- **Severity:** HIGH
- **Upstream PR Relation:** NONE (distinct from S-77 and S-104)

## Root Cause
In `src/TESShared/Package.cpp:505-511`, `TESPackage::Load` handles `'DIDE'` (`EDID`) by calling `_alloca(apFile->GetChunkSize())` even though the immediately following `apFile->GetChunkData(pMessage, 0x200)` never reads more than `0x200` bytes and `TESForm::SetFormEditorID` (`TESForm.h:305`) is a runtime no-op. Because `TESFile::NextChunk` (`TESFile.cpp:964-970`) honors `'XXXX'` 32-bit size overrides up to `0xFFFFFFFF` without clamping (and `_alloca` allocations inside the chunk loop persist until `TESPackage::Load` returns), a `.esp` with a large `'XXXX'` + `'EDID'` (or repeated `'EDID'` subrecords) triggers `__chkstk` guard-page exhaustion (`0xC00000FD` `STATUS_STACK_OVERFLOW`). Also, `GetChunkSize() == 0` leaves `pMessage` uninitialized because `GetChunkData` returns early on `!m_actualChunkSize`.

## Standalone Reproduction (`Oblivion64.exe`)
1. Create a minimal `.esp` with a single `PACK` record containing subrecord `XXXX` (`length = 4`, payload `0x01000000`) followed by `EDID` (`length = 0`).
2. Enable the `.esp` and launch `Oblivion64.exe`.
3. Observe immediate `0xC00000FD` (`STATUS_STACK_OVERFLOW`) at `src/TESShared/Package.cpp:507` during plugin load.

## Ripple Targets
- `src/TESShared/Package.cpp:505-511` (`TESPackage::Load`)
- Sibling `TESForm::Load` handlers in `src/TESShared/` using `_alloca(apFile->GetChunkSize())` outside S-77 / S-104

- **Audit Unit / Packet:** `AU-1B-4-1` / `PKT-w71b41-05` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
- **Status:** **PROMOTED -> [`G-186`](../G-186/README.md)** (confirmed `0xC00000FD` in `vib_run_11`, Build `#1`, `W7S113PackEdid.esp`, `rva+0x8110d7 [chkstk.asm:109]`)
