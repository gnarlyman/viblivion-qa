# G-192: OBSE `ShowError` / `ShowWarning` Double-Format Crash on `'%'` Diagnostics (`FAST_FAIL_INVALID_ARG`)

| Field | Value |
| --- | --- |
| **ID** | `G-192` (promoted from [`S-208`](../S-208/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Format-String Bug & OBSE Runtime (`PB-004`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#46`](https://github.com/gnarlyman/viblivion/pull/46)) — Runtime-confirmed `0xC0000409` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** |
| **Root Cause** | `src/OBSE/ScriptUtils.cpp:28-40` (`ShowError` / `ShowWarning`), `src/OBSE/GameAPI.cpp:35-39` (`Console_Print`), `src/OBSE/common/IDebugLog.cpp:128-131` (`_MESSAGE`), `src/OBSE/Utilities.cpp:512-528` (`ErrOutput::vShow`) |

## Evidence

- **Run:** `vib_run_18` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=1`, `frames_run=181`, `wall_seconds=105.62 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `FAST_FAIL_INVALID_ARG`, `params=['0x5']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.22808.dmp` (`5847.4 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_18\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x81a954 [invalid_parameter.cpp:237]`
- **Stack Candidates:** `rva+0x818498 [corecrt_internal_stdio_output.h:1720]`, `rva+0x265d0e [Interface.cpp:2038]`, `rva+0x4a0ccb [GameAPI.cpp:39]`, `rva+0x4981c4 [IDebugLog.cpp:131]`, `rva+0x41f95a [IDebugLog.h:115]`, `rva+0x4c053b [Utilities.cpp:528]`
- **`Harness.log`:**
  ```
  103.033 con: > eval "a" % 2
  103.033 con: Invalid operands for operator 
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   eval "a" % 2
   ```
3. **Actual result:** Console prints `Invalid operands for operator ` (truncated at `%`) and `Oblivion64.exe` crashes immediately with `0xC0000409` (`FAST_FAIL_INVALID_ARG`) when `vsprintf_s` inside `_MESSAGE` re-parses the already formatted diagnostic as a format string.

## Proposed Fix

Change `ShowError` and `ShowWarning` (`src/OBSE/ScriptUtils.cpp:30-37`) to call `Console_Print("%s", msg);` and `_MESSAGE("%s", msg);` (or `_MESSAGE_D(msg);`), and audit remaining `Console_Print` / `_MESSAGE` call sites in `src/OBSE/` for non-literal first arguments.
