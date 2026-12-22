# G-184: `TESForm::LoadData` 16-Bit Chunk Size Truncation (`_alloca(0)` 64 KB Stack Smash)

| Field | Value |
| --- | --- |
| **ID** | `G-184` (promoted from [`S-117`](../S-117/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Stack Buffer Overflow & Plugin Loading (`PB-004`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000409` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** Captured during the [H-511](../H-511/README.md) game-data outage; this crash path does not use the missing folders. Clean-install rerun pending. |
| **Root Cause** | `src/TESShared/TESForm.cpp:1645-1711` (`TESForm::LoadData`), `src/TESShared/TESFile.cpp:970-981` |

## Evidence

- **Run:** `vib_run_10` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=0`, `frames_run=0`, `wall_seconds=21.14 s`, `clean_quit=false`)
- **Plugin State:** `W7S117LoadData.esp` (`65,703` bytes, enabled in `Plugins.txt`; `MISC` record with `XXXX=0x00010000`, `DATA len=0`, and `65,536` `'A'` bytes)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.4392.dmp` (`691.7 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_10\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x810dc5 [gs_report.c:220]`
- **Stack Candidates:** `rva+0x7c313 [TESForm.cpp:1651]`, `rva+0x7c2a0 [TESForm.cpp:1646]`, `rva+0xcf3f2 [TESFile.cpp:981]`

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the test plugin using [`repro/build_w7s117_esp.py`](repro/build_w7s117_esp.py):
   ```
   python build_w7s117_esp.py W7S117LoadData.esp
   ```
2. Copy `W7S117LoadData.esp` into `Data\` and enable it in `Plugins.txt`.
3. Launch `Oblivion64.exe`.
4. **Actual result:** Immediate startup stack buffer overrun (`0xC0000409`) inside `TESForm::LoadData` before reaching the main menu (`UInt16 sSize = 0x10000` wraps to `0`, `_alloca(0)` returns a 0-byte buffer, and `GetChunkData(pData, 0)` copies all 65,536 bytes onto the stack).

## Proposed Fix

Store `apFile->GetChunkSize()` in a `UInt32` (rejecting oversized `DATA` chunks), pass an explicit non-zero buffer capacity to `GetChunkData`, replace `_alloca` with a bounded stack/heap buffer, and check `sOffset + width <= sSize` for every trailing component read (including `TESAttributes`'s 8-byte `memcpy`).
