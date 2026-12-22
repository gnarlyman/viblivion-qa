# G-169: `ExpressionEvaluator::ConvertDefaultArg` unbounded `strcpy` overflows fixed stack buffers (`0xC0000409`)

| Field | Value |
| --- | --- |
| **ID** | `G-169` (promoted from [`S-23`](../S-23/README.md)) |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Stack Buffer Overflow |
| **Status** | **OPEN — Runtime-confirmed on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/OBSE/ExpressionEvaluator.cpp:406-417`; `src/OBSE/Hooks_Script.cpp:252-258`; `src/OBSE/Commands_Script.cpp:154-164, 206-211` |

## Evidence

- **Run:** `vib_run_13808` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, frame `182`, `23.13 s`)
- **Crash:** `exit_code = 0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.30204.dmp` (`1.0 GB`)
- **Symbolized Stack:**
  - `rva+0x810dc5` `gs_report.c:220`
  - `rva+0x4830ae` `Commands_Script.cpp:206`
  - `rva+0x48119e` `Commands_Script.cpp:211`
  - `rva+0x49e4cb` `ExpressionEvaluator.cpp:749`
  - `rva+0x49ebb0` `ExpressionEvaluator.cpp:273`
  - `rva+0x441f39` `Commands_General.cpp:38`

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or new game).
2. Open the console (`` ` ``) and execute a single line passing a 270-character string literal to `HasVariable`:
   ```
   eval HasVariable "<270 'A' characters>" CharacterGen
   ```
3. **Actual result:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash smashing `char varName[256]`.

## Proposed Fix

Replace raw `strcpy(out, str)` in `ExpressionEvaluator::ConvertDefaultArg` with a bounded copy and audit/size all 25+ `kParamType_String` stack buffers across `src/OBSE/Commands_*.cpp`.
