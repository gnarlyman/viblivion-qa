# G-186: `TESPackage::Load` `'DIDE'` Unbounded `_alloca(apFile->GetChunkSize())` Stack Overflow

| Field | Value |
| --- | --- |
| **ID** | `G-186` (promoted from [`S-113`](../S-113/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Plugin Loading Stack Overflow (`PB-004`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC00000FD` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** Captured during the [H-511](../H-511/README.md) game-data outage; this crash path does not use the missing folders. Clean-install rerun pending. |
| **Root Cause** | `src/TESShared/Package.cpp:505-511` (`TESPackage::Load`), `src/TESShared/TESFile.cpp:964-970` |

## Evidence

- **Run:** `vib_run_11` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=0`, `frames_run=0`, `wall_seconds=21.22 s`, `clean_quit=false`)
- **Plugin State:** `W7S113PackEdid.esp` (`146` bytes, enabled in `Plugins.txt`; `PACK` record with `XXXX=0x01000000` followed by `EDID len=0`)
- **Exception:** `exit_code=3221225725` (**`0xC00000FD`** `STATUS_STACK_OVERFLOW`, `params=['0x1', '0x64e8c03000']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.18280.dmp` (`699.0 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_11\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x8110d7 [chkstk.asm:109]`

## Standalone Reproduction (`Oblivion64.exe` only)

1. Generate the 146-byte test plugin using [`repro/build_w7s113_esp.py`](repro/build_w7s113_esp.py):
   ```
   python build_w7s113_esp.py W7S113PackEdid.esp
   ```
2. Copy `W7S113PackEdid.esp` into `Data\` and enable it in `Plugins.txt`.
3. Launch `Oblivion64.exe`.
4. **Actual result:** Immediate startup `0xC00000FD` (`STATUS_STACK_OVERFLOW`) in `__chkstk` before reaching the main menu.

## Proposed Fix

Remove `_alloca(apFile->GetChunkSize())` in `TESPackage::Load`'s `'DIDE'` handler and use a fixed `char pMessage[0x200] = {}` buffer (matching the `0x200` cap passed to `GetChunkData`) or skip the subrecord entirely when `SetFormEditorID` is a no-op.
