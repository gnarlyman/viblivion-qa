# S-209: ExpressionParser::ParseUserFunctionCall passes null Script::GetText() into std::string when compiling Call on stripped-SCTX scripts

| Field | Value |
|---|---|
| **ID** | `S-209` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-012` (`OBSE_RUNTIME`, `RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`Script::GetText()` (`src/TESShared/TESScript.h:319`) returns `char* m_text`, which is legitimately `nullptr` for compiled `SCPT` records lacking the optional `SCTX` source-text subrecord. When compiling `Call <ScriptEditorID>` at runtime via console or `RunScriptLine`, `ExpressionParser::ParseUserFunctionCall` (`src/OBSE/ScriptUtils.cpp:2018-2028`) reads `funcScriptText = funcScript->GetText()`, skips the recursive `cScriptName` override for non-self calls, and passes `funcScriptText` (`nullptr`) directly to `GetUserFunctionParams(const std::string& scriptText, ...)` (`ScriptUtils.cpp:1879`). Implicit construction of `std::string(nullptr)` dereferences `0x0` in `strlen`, crashing `Oblivion64.exe` with `0xC0000005`.

## Chronological Witness (`T0..T3`)
- **T0 (`src/TESShared/TESScript.h:319`):** Target `Script` form has `m_text == nullptr` (no `SCTX` subrecord).
- **T1 (`src/TESShared/TESScriptCompiler.cpp:1663`):** Console `Call TestNoSctxFn` runs `CompilePartialScript` (`cScriptName = "SysWindowCompileAndRun"`) -> `ParseUserFunctionCall`.
- **T2 (`src/OBSE/ScriptUtils.cpp:2018-2025`):** `funcScriptText` is `nullptr` and `_stricmp` does not match `cScriptName`.
- **T3 (`src/OBSE/ScriptUtils.cpp:2028`):** `GetUserFunctionParams(funcScriptText, ...)` invokes `std::string(nullptr)` -> `0xC0000005` AV.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Enable a minimal 1-record `.esp` containing a compiled `SCPT` (`TestNoSctxFn`) without `SCTX`, launch `Oblivion64.exe`, open the console, and run `Call TestNoSctxFn`.
2. **Confirming Oracle:** `0xC0000005` null-dereference crash in `std::string` constructor from `ParseUserFunctionCall` (`ScriptUtils.cpp:2028`).

## Proposed Fix & Ripple Surface
- Null-guard `GetEditorID(funcScript)` and `m_scriptBuf->cScriptName.m_data` before `_stricmp` at `ScriptUtils.cpp:2021`, and check `if (!funcScriptText)` before `GetUserFunctionParams(...)` at line `2028` (emitting `kError_UserFunctionParamsUndefined` and returning `false`).

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
