# G-177: `TESFile::DecompressCurrentForm` `0xFFFFFFFF + 1` Wraparound Heap Write Overflow

| Field | Value |
| --- | --- |
| **ID** | `G-177` (promoted from [`S-75`](../S-75/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Buffer Overflow & Plugin Loading (`PB-004`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000005` on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/TESShared/TESFile.cpp:1050-1083` (`DecompressCurrentForm`) |

## Evidence

- **Run:** `vib_run_13853` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 1`, `frames_run=0`, `wall_seconds=63.66 s`, `clean_quit=false`; prior timeout-truncated attempt `vib_run_13847`)
- **Plugin State:** `W6S75Decomp.esp` (`194` bytes, enabled in `Plugins.txt`; one compressed `MISC` record with `flags=0x00040000`, `length=0xFFFFFFFF`, 64 trailing `'A'` bytes)
- **Exception:** `exit_code=3221225477` (**`0xC0000005`**, `params=['0x1', '0x1bd72d34000']` — **write AV** onto unmapped page-heap guard page)
- **Crash Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.20432.dmp` (`3801.9 MB`, `MOD: vib_run_13853`)
- **Symbolized Fault:** `rva+0x8e5f68 [memcpy.asm:408]` (inside `NiBinaryStream::Read(compressed, 0xFFFFFFFF)` after `UInt32 allocationSize = 0xFFFFFFFF + 1` wrapped to `0`)

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the 194-byte plugin using [`repro/build_w6s75_esp.py`](repro/build_w6s75_esp.py):
   ```
   python build_w6s75_esp.py W6S75Decomp.esp
   ```
2. Place `W6S75Decomp.esp` in `Data\` and enable it in `Plugins.txt`.
3. Launch `Oblivion64.exe` (page-heap / `--guard-heap 1` makes the overflow fault immediately on the guard page).
4. **Actual result:** Immediate startup heap write overflow (`0xC0000005`) before reaching the main menu.

## Proposed Fix

Guard `if (m_currentform.length < 4 || m_currentform.length == 0xFFFFFFFF) return;` at entry to `TESFile::DecompressCurrentForm`, check `pDecompressedFormBuffer != nullptr`, and free `compressed` on `inflateInit` failure.
