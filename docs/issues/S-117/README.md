# TESForm::LoadData 16-Bit Chunk Size Truncation (`_alloca(0)` Stack Smash) & Unchecked Component OOB Stack Reads

- **Classification:** Game Issue — Vanilla byte-matching decompilation memory-safety bug (`PB-004` / `BUFFER_ARITHMETIC`)
- **Severity:** CRITICAL | **PR Relation:** NONE
- **Location:** `src/TESShared/TESForm.cpp:1645-1711` (`TESForm::LoadData`)

## Root Cause
1. `TESForm::LoadData` stores `UInt32 TESFile::GetChunkSize()` (`m_actualChunkSize`, populated by valid 4-byte `'XXXX'` extended-size subrecords at `TESFile.cpp:970-978`) into `UInt16 sSize`. When `m_actualChunkSize` is a non-zero multiple of `0x10000` (e.g., `0x00010000`), `sSize` wraps to `0`, `_alloca(0)` returns a 0-byte stack pointer, and `apFile->GetChunkData(pData, 0)` bypasses `if (maxSize && m_actualChunkSize > maxSize)` because `maxSize == 0` is its unbounded sentinel—writing 65,536 bytes onto `LoadData`'s stack frame.
2. Trailing component parsers (`TESValueForm`, `TESHealthForm`, `TESWeightForm`, `TESQualityForm`, `TESAttackDamageForm`) check only `sOffset < sSize` instead of `sOffset + width <= sSize` (up to 3-byte OOB stack read), and `TESAttributes` (`if (pAttributes)`) checks no bound at all before reading 8 bytes via `memcpy(cAttribute, pData + sOffset, 8)`.

## Standalone Reproduction (`Oblivion64.exe`)
1. Place a minimal active `.esp` in `Data/` and `Plugins.txt` containing `GRUP(MISC)` -> `MISC` -> `'XXXX'` (`size=4`, `0x00010000`) -> `'DATA'` (`size=0`, followed by 65,536 `'A'` bytes).
2. Launch `Oblivion64.exe`.
3. Observe deterministic startup crash (`0xC0000409` / `0xC0000005`) during plugin load inside `TESForm::LoadData`.

- **Audit Unit / Packet:** `AU-1B-4-2` / `PKT-w71b42-01` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Status:** **PROMOTED -> [`G-184`](../G-184/README.md)** (confirmed `0xC0000409` in `vib_run_10`, Build `#1`, `W7S117LoadData.esp`, `gs_report.c:220` / `TESForm.cpp:1651`)
