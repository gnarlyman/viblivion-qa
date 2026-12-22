# G-187: `TES::SaveWorld` `char[0x104]` Stack Buffer Overrun from Unchecked `0x200`-Byte Script Argument

| Field | Value |
| --- | --- |
| **ID** | `G-187` (promoted from [`S-112`](../S-112/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Stack Buffer Overrun (`PB-004`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000409` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** Captured during the [H-511](../H-511/README.md) game-data outage; this crash path does not use the missing folders. Clean-install rerun pending. |
| **Root Cause** | `src/TESShared/TES.cpp:1749-1766` (`TES::SaveWorld`), `src/TESShared/TESScriptFunctions.cpp:3701-3709` (`Script::SaveWorldFunction`) |

## Evidence

- **Run:** `vib_run_2` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=0`, `frames_run=198`, `wall_seconds=29.20 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.2352.dmp` (`853.3 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_2\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x810dc5 [gs_report.c:220]`
- **Stack Candidates:** `rva+0xb9ea9 [TES.cpp:1764]`, `rva+0xb9e2d [TES.cpp:1753]`
- **`Harness.log` Tail:**
  ```
  102.566 con: > coc TestingHall
  103.316 con: > SaveWorld <300 'A' characters>
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   SaveWorld <300 'A' characters>
   ```
3. **Actual result:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) inside `TES::SaveWorld` (`strcpy`/`strcat` write 305 bytes into `char pfileName[0x104]`).

## Proposed Fix

Replace `strcpy` + `strcat` in `TES::SaveWorld` with `snprintf(pfileName, sizeof(pfileName), "%s.hkx", apFileName)` (and similarly convert `TES::PreloadTemporaryParticleEffects`'s `sprintf` at `TES.cpp:999` tracked in `S-112`).
