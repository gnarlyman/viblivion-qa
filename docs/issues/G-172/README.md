# G-172: `ExpressionEvaluator::Evaluate` NULL dereference on invalid `kRetnType_Array` return (`0xC0000005`)

| Field | Value |
| --- | --- |
| **ID** | `G-172` (promoted from [`S-26`](../S-26/README.md)) |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Expression Evaluator |
| **PR Relation** | `NONE` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#46`](https://github.com/gnarlyman/viblivion/pull/46)) — Runtime-confirmed `0xC0000005` on `origin/main` @ `81c0ecd` (Build `#355`)** |
| **Root Cause** | `src/OBSE/ExpressionEvaluator.cpp:769-815` (plus sibling off-by-one at `:324, 337` and `ExpressionEvaluator.h:82-85`) |

## Evidence

- **Run:** `vib_run_13819` (Build `#355` `static-audit-81c0ecd`, `--guard-heap 0`, frame `182`, `31.71 s`)
- **Crash:** `exit_code = 0xC0000005` (null read at `0x8`)
- **Dump:** `E:\ViblivionQA\dumps\Oblivion64.exe.30212.dmp` (`1020.8 MB`)
- **Harness.log:**
  ```
  103.049 con: > eval GetArrayVariable "tauntCount" CharacterGen
  103.049 con: Error in script ff0008fd:  in File: Savegame
  103.049 con: A command returned an invalid array
      Offset: 0x0000 Command: GetArrayVariable
  ```
- **Symbolized Fault (`var/symbolize_dmp.py`):**
  - `rva+0x49e6ed` `ExpressionEvaluator.cpp:812` (`curToken->Type()` on `NULL`)
  - `rva+0x49ebb0` `ExpressionEvaluator.cpp:273`
  - `rva+0x441f39` `Commands_General.cpp:38`

## Standalone Reproduction (`Oblivion64.exe` only, any save with non-zero quest variable)

1. Launch `Oblivion64.exe` and load any save where a quest numeric variable is non-zero (e.g., `weye.ess`, where `CharacterGen.tauntCount == 3`).
2. Open the console (`` ` ``) and execute:
   ```
   eval GetArrayVariable "tauntCount" CharacterGen
   ```
   (From any other save or new game, substitute any quest variable holding a non-zero number not matching an existing `ArrayID`.)
3. **Actual result:** `A command returned an invalid array` followed immediately by `0xC0000005` null read (`0x8`) at `ExpressionEvaluator.cpp:812`.

## Proposed Fix

Abort/return `NULL` cleanly (after `delete oldToken;`) in the `kRetnType_Array` error arm and `default:` arm of `ExpressionEvaluator::Evaluate` instead of falling through to `curToken->Type()` with `curToken == NULL`. Also fix the sibling off-by-one `NumArgs() < fmtStringPos` -> `<=` in `ExtractFormatStringArgs:324` and guard `OverriddenScriptFormatStringArgs` ctor.
