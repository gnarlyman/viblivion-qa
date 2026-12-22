# G-191: OBSE `ExtractFormattedString` Unbounded `sprintf` 16 KB Stack Buffer Overrun

| Field | Value |
| --- | --- |
| **ID** | `G-191` (promoted from [`S-200`](../S-200/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Stack Buffer Overrun & OBSE Runtime (`PB-004`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#46`](https://github.com/gnarlyman/viblivion/pull/46)) — Runtime-confirmed `0xC0000409` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** |
| **Root Cause** | `src/OBSE/GameAPI.cpp:929` (`ExtractFormattedString`), `src/OBSE/Commands_Console.cpp:34-46` (`PrintToConsole`) |

## Evidence

- **Run:** `vib_run_17` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=1`, `frames_run=181`, `wall_seconds=110.65 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `STATUS_STACK_BUFFER_OVERRUN`, `params=['0x2']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.5112.dmp` (`5850.0 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_17\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x810dc5 [gs_report.c:220]`
- **Stack Candidate:** `rva+0x43be17 [Commands_Console.cpp:46]`
- **`Harness.log`:**
  ```
  103.033 con: > PrintToConsole "%20000.0f" 1
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   PrintToConsole "%20000.0f" 1
   ```
3. **Actual result:** Immediate `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`) crash as `sprintf` expands `"%20000.0f"` into the caller's `char buffer[0x4000]` (16,384-byte) stack buffer.

## Proposed Fix

Replace `sprintf` at `src/OBSE/GameAPI.cpp:929` with `snprintf(buffer, kMaxMessageLength, ...)` (and address the sibling trailing-`'%'` `fmtString.at(strIdx + 1)`, unescaped `%z`/`%Z` format-string injection, `argIdx < maxArgs`, `numArgs >= fmtStringPos + 1`, and `ShowCompilerError` format-string defects tracked in `S-200`).
