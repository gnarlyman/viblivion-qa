# S-76: `TESFile::ReadChunkHeader` & `GetChunkData` `'XXXX'` Stack Buffer Overflow, Unbounded Recursion & Decompressed Heap OOB Reads

| Field | Value |
|---|---|
| **ID** | `S-76` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-176`](../G-176/README.md)** (confirmed `0xC0000005` in `vib_run_13846`, Build `#355`, unchecked `W6S76Xxxx.esp`, `rva+0xcee12 [TESFile.cpp:1399]`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESFile::ReadChunkHeader()` and `TESFile::GetChunkData()` (`TESFile.cpp:864-983`) violate four subrecord buffer invariants:
1. **`'XXXX'` Stack Buffer Overflow (`:976-981`):** `GetChunkData(&tempint, 0)` passes `maxSize = 0` for a 4-byte stack `UInt32 tempint`, bypassing `GetChunkData`'s `if (maxSize && ...)` check (`:873`) and reading up to `65,535` bytes onto the stack.
2. **Unbounded `'XXXX'` Recursion (`:980`):** `ReadChunkHeader -> NextChunk -> ReadChunkHeader` recurses without bound on consecutive `'XXXX'` subrecords (`0xC00000FD`).
3. **Decompressed Header 5-Byte Heap OOB Read (`:963-966`):** Tests `ichunkoffset < iDecompressedFormBufferSize` instead of `ichunkoffset + sizeof(CHUNK) <= iDecompressedFormBufferSize` before `*(CHUNK*)pBuffer`.
4. **Decompressed Payload Heap OOB Read / Null Deref (`:895-897, 934-936`):** Calls `memcpy` from `pDecompressedFormBuffer + ichunkoffset` without verifying `pDecompressedFormBuffer != nullptr` or `ichunkoffset + copyLen <= iDecompressedFormBufferSize`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESFile.cpp:654,1194`):** `BuildFileList` opens every `.esp`/`.esm` in `Data\` (even unchecked) and calls `LoadTESInfo() -> GetTESForm() -> ReadChunkHeader()`.
- **T1 (`src/TESShared/TESFile.cpp:976-979`):** `'XXXX'` subrecord with `length = 0x0100` invokes `GetChunkData(&tempint, 0)`.
- **T2 (`src/TESShared/TESFile.cpp:873,906`):** `TESFile_ReadRaw` writes 256 bytes into 4-byte stack `tempint` -> `0xC0000409` `/GS` stack smash.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Place an unchecked `.esp` with a 256-byte `'XXXX'` subrecord in `Data\` and launch `Oblivion64.exe --guard-heap 1`; confirm immediate `0xC0000409` crash in `TESFile::ReadChunkHeader`.

## Proposed Fix & Ripple Surface
- Pass `sizeof(tempint)` (and require `m_actualChunkSize == sizeof(UInt32)`) for `'XXXX'`, convert `'XXXX'` chaining to an iterative single-step read, enforce `pDecompressedFormBuffer && ichunkoffset <= iDecompressedFormBufferSize - requiredBytes` in both `ReadChunkHeader` and `GetChunkData`, and audit sibling `GetChunkData(..., 0)` struct loaders.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
