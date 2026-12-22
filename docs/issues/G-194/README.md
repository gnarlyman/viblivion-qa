# G-194: OBSE `Eval_Integer` Unhandled `0xC0000095` (`EXCEPTION_INT_OVERFLOW`) on `INT64_MIN % -1`

| Field | Value |
| --- | --- |
| **ID** | `G-194` (promoted from [`S-210`](../S-210/README.md)) |
| **Domain** | Game Issue (`viblivion`) / 64-bit / x64 & OBSE Runtime (`PB-011`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Runtime-confirmed `0xC0000095` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** |
| **Root Cause** | `src/OBSE/ScriptUtils.cpp:308-318` (`Eval_Integer`, `kOpType_Modulo`) |

## Evidence

- **Run:** `vib_run_20` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=1`, `frames_run=181`, `wall_seconds=102.62 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221225621` (**`0xC0000095`** `EXCEPTION_INT_OVERFLOW`, `params=[]`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.27320.dmp` (`5846.7 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_20\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x4b142c [ScriptUtils.cpp:317]`
- **`Harness.log`:**
  ```
  103.033 con: > eval (0 - (2 ^ 63)) % -1
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   eval (0 - (2 ^ 63)) % -1
   ```
3. **Actual result:** Immediate unhandled `0xC0000095` (`EXCEPTION_INT_OVERFLOW`) crash on x64 hardware `idiv` at `ScriptUtils.cpp:317`.

## Proposed Fix

Guard `kOpType_Modulo` in `Eval_Integer` (`src/OBSE/ScriptUtils.cpp:316`): if `l == INT64_MIN && r == -1`, return `ScriptToken::Create(0.0)` instead of executing `l % r` (and similarly guard `kOpType_ModuloEquals` and out-of-range shift counts in `kOpType_LeftShift` / `kOpType_RightShift`).
