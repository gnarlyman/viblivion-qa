# G-193: OBSE `AssignableStringArrayElementToken` Uncaught `std::out_of_range` Abort on Out-of-Range Subscript

| Field | Value |
| --- | --- |
| **ID** | `G-193` (promoted from [`S-207`](../S-207/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Unhandled Exception & OBSE Runtime (`PB-004`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#46`](https://github.com/gnarlyman/viblivion/pull/46)) — Runtime-confirmed `0xC0000409` abort on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** |
| **Root Cause** | `src/OBSE/ScriptTokens.cpp:253-260` (`AssignableStringArrayElementToken`), `src/OBSE/ScriptUtils.cpp:766-787` (`Eval_Subscript_Elem_Number` / `Eval_Subscript_Elem_Slice`) |

## Evidence

- **Run:** `vib_run_19` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=1`, `frames_run=182`, `wall_seconds=102.61 s`, `clean_quit=false`)
- **Exception:** `exit_code=3221226505` (**`0xC0000409`** `FAST_FAIL_FATAL_APP_EXIT` / `abort()`, `params=['0x7']`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.8860.dmp` (`5844.3 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_19\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x836f75 [abort.cpp:77]`
- **Stack Candidates:** `rva+0x81a9a2 [terminate.cpp:58]`, `rva+0x8129bf [throw.cpp:80]`, `rva+0x80cf5a [xthrow.cpp:23]`, `rva+0x6db30 [xstring:482]`, `rva+0x4adab8 [ScriptTokens.cpp:258]`, `rva+0x4aebb1 [ScriptTokens.cpp:195]`, `rva+0x4b5c59 [ScriptUtils.cpp:2908]`, `rva+0x49e850 [ExpressionEvaluator.cpp:838]`, `rva+0x49ebb0 [ExpressionEvaluator.cpp:273]`
- **`Harness.log`:**
  ```
  103.049 con: > eval (ar_List "abc")[0][10]
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   eval (ar_List "abc")[0][10]
   ```
3. **Actual result:** Immediate `0xC0000409` (`FAST_FAIL_FATAL_APP_EXIT`) termination via `std::terminate()` / `abort()` when `elemStr.substr(lbound, ubound - lbound + 1)` throws an uncaught `std::out_of_range`.

## Proposed Fix

Guard `elemStr.empty() || lower >= elemStr.length()` (leaving `substring` empty and invalidating assignment bounds), clamp `upper >= elemStr.length()` to `elemStr.length() - 1`, pass clamped bounds to `elemStr.substr`, and apply the matching empty-string / `>=` fix in `AssignableStringVarToken`.
