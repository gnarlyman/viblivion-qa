# S-207: AssignableStringArrayElementToken passes unclamped lbound/ubound to std::string::substr, aborting Oblivion64.exe via uncaught std::out_of_range

| Field | Value |
|---|---|
| **ID** | `S-207` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-004` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-193`](../G-193/README.md)** (confirmed `0xC0000409` `FAST_FAIL_FATAL_APP_EXIT` in `vib_run_19`, Build `#1`, `guard_heap=1`, `eval (ar_List "abc")[0][10]`, `rva+0x836f75 [abort.cpp:77]` <- `ScriptTokens.cpp:258`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `src/OBSE/ScriptTokens.cpp:253-260`, `AssignableStringArrayElementToken::AssignableStringArrayElementToken` retrieves `elemStr` from `g_ArrayMap`, updates member `upper`, and then calls `elemStr.substr(lbound, ubound - lbound + 1)` with the unclamped constructor arguments `lbound` and `ubound`. Direct callers `Eval_Subscript_Elem_Number` and `Eval_Subscript_Elem_Slice` (`src/OBSE/ScriptUtils.cpp:766-787`) convert script indices directly to `UInt32` with no bounds validation, and `ExpressionEvaluator` contains no `try/catch` block. Any out-of-range or negative index on an array string element throws an uncaught `std::out_of_range`, terminating `Oblivion64.exe` via `std::terminate()`. Both `AssignableStringVarToken` and `AssignableStringArrayElementToken` also underflow `len - 1` on empty strings and clamp `upper` with `>` instead of `>=`.

## Chronological Witness (`T0..T3`)
- **T0 (`src/OBSE/ScriptUtils.cpp:766`):** Script or console evaluates `(ar_List "abc")[0][10]` (or `ar[0][10]`).
- **T1 (`src/OBSE/ScriptUtils.cpp:775`):** `Eval_Subscript_Elem_Number` invokes `ScriptToken::Create(element, 10, 10)`.
- **T2 (`src/OBSE/ScriptTokens.cpp:259`):** `AssignableStringArrayElementToken` calls `elemStr.substr(10, 1)` on 3-byte `"abc"`.
- **T3 (`src/OBSE/ScriptTokens.cpp:259`):** `std::string::substr` throws uncaught `std::out_of_range` -> `std::terminate()` aborts `Oblivion64.exe`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe`, load any save or start a new game, open the console, and run `eval (ar_List "abc")[0][10]`.
2. **Confirming Oracle:** Immediate `std::terminate()` / `0xC0000409` abort from `AssignableStringArrayElementToken` (`ScriptTokens.cpp:259`).

## Proposed Fix & Ripple Surface
- Guard `elemStr.empty() || lower >= elemStr.length()` (setting `substring.clear()` and invalidating assignment bounds), clamp `upper` with `>= elemStr.length()` to `elemStr.length() - 1`, pass clamped `(lower, upper - lower + 1)` to `elemStr.substr`, apply the matching empty-string/`>=` fix in `AssignableStringVarToken`, and handle negative indices consistently in `Eval_Subscript_Elem_Number`/`Slice`.

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
