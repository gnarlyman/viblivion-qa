# S-75: `TESFile::DecompressCurrentForm` Integer Wraparound (`0xFFFFFFFF + 1`) Heap Overflow & `length < 4` Unsigned Underflow

| Field | Value |
|---|---|
| **ID** | `S-75` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-177`](../G-177/README.md)** (confirmed `0xC0000005` write AV in `vib_run_13853`, Build `#355`, `--guard-heap 1`, `W6S75Decomp.esp`, `rva+0x8e5f68 [memcpy.asm:408]`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESFile::DecompressCurrentForm()` (`TESFile.cpp:1047-1099`) validates only `m_currentform.length != 0` before computing `UInt32 allocationSize = m_currentform.length + 1` and subtracting the 4-byte uncompressed-size prefix:
1. When `m_currentform.length == 0xFFFFFFFF`, `allocationSize` wraps modulo `2^32` to `0`; `g_formHeap.AllocateMemory(0, 1)` returns a non-null 0-byte buffer (`MemoryHeap.cpp:1006-1012`), and `NiBinaryStream::Read(compressed, 0xFFFFFFFF)` overwrites heap memory past `compressed` with all remaining bytes of the plugin file.
2. When `1 <= m_currentform.length <= 3`, `*(UInt32*)compressed` (`:1062`) over-reads a 2..3-byte allocation, and `zstream.avail_in = m_currentform.length - 4` (`:1079`) underflows unsigned `UInt32` to `~4 GiB` starting at OOB pointer `compressed + 4`.
3. Early return on `inflateInit` failure (`:1076`) also leaks `compressed`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESDataHandler.cpp:635-717`):** `ConstructObjectList` visits a compressed record (`flags & 0x40000`) with `length = 0xFFFFFFFF` or `length = 1..3`.
- **T1 (`src/TESShared/TESFile.cpp:960`):** `ReadChunkHeader` calls `DecompressCurrentForm()`.
- **T2 (`src/TESShared/TESFile.cpp:1054-1058`):** `0xFFFFFFFF + 1` wraps to `0`, allocating 0 bytes and overflowing `compressed` inside `NiBinaryStream::Read`.
- **T3 (`src/TESShared/TESFile.cpp:1062,1079-1083`):** For `length = 1..3`, `*(UInt32*)compressed` and `inflate()` (`avail_in = length - 4`, `next_in = compressed + 4`) read out of bounds.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Enable a minimal `.esp` with one compressed `MISC` record (`length = 0xFFFFFFFF` + 64 trailing bytes, or `length = 1` + 1 byte) and run `Oblivion64.exe --guard-heap 1`; confirm immediate `0xC0000005` AV in `TESFile::DecompressCurrentForm`.

## Proposed Fix & Ripple Surface
- Guard `if (m_currentform.length < 4 || m_currentform.length == 0xFFFFFFFF) return;` at entry to `DecompressCurrentForm`, check `pDecompressedFormBuffer != nullptr` after `FormHeapAllocate(decompressedSize)`, free `compressed` on `inflateInit` failure, and pair with `GetChunkData`/`ReadChunkHeader` decompressed bounds checks.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
