# G-176: `TESFile::ReadChunkHeader` `'XXXX'` `GetChunkData(&tempint, 0)` Stack Buffer Overflow on Unchecked `.esp`

| Field | Value |
| --- | --- |
| **ID** | `G-176` (promoted from [`S-76`](../S-76/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Buffer Overflow & Plugin Loading (`PB-004`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000005` on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESFile.cpp:873, 963-981` (`NextChunk` -> `ReadChunkHeader` -> `GetChunkData(&tempint, 0)`) |

## Evidence

- **Run:** `vib_run_13846` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, `frames_run=0`, `wall_seconds=23.24 s`, `clean_quit=false`)
- **Plugin State:** `W6S76Xxxx.esp` (`319` bytes) placed in `Data\` **unchecked** (NOT listed in `Plugins.txt`)
- **Exception:** `exit_code=3221225477` (**`0xC0000005`**, `params=['0x0', '0xffffffffffffffff']` — non-canonical address dereference from overwritten `'A'` bytes)
- **Crash Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe(1).7896.dmp` (`729.0 MB`, `MOD: vib_run_13846`)
- **Symbolized Fault:** `rva+0xcee12 [TESFile.cpp:1399]` (immediately following `ReadChunkHeader()` call in `TESFile::NextChunk` at `:1397`; `rsp` memory not captured)

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the unchecked 319-byte test plugin using [`repro/build_w6s76_esp.py`](repro/build_w6s76_esp.py):
   ```
   python build_w6s76_esp.py W6S76Xxxx.esp
   ```
2. Copy `W6S76Xxxx.esp` into `Data\` (**do not** add it to `Plugins.txt`).
3. Launch `Oblivion64.exe`.
4. **Actual result:** Immediate startup crash (`0xC0000005`) during `BuildFileList` -> `LoadTESInfo` before reaching the main menu.

## Proposed Fix

Pass `sizeof(tempint)` (requiring `m_actualChunkSize == sizeof(UInt32)`) for `'XXXX'` in `TESFile::ReadChunkHeader`, convert `'XXXX'` chaining from recursion to an iteration, and enforce `pDecompressedFormBuffer && ichunkoffset <= iDecompressedFormBufferSize - requiredBytes` in `ReadChunkHeader` / `GetChunkData`.
