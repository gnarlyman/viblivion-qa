# S-208: OBSE ShowError/ShowWarning pass pre-formatted diagnostics as format string to Console_Print and _MESSAGE, crashing on '%' modulo errors or '%s'/'%n' tokens

| Field | Value |
|---|---|
| **ID** | `S-208` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-004` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-192`](../G-192/README.md)** (confirmed `0xC0000409` `FAST_FAIL_INVALID_ARG` in `vib_run_18`, Build `#1`, `guard_heap=1`, `eval "a" % 2`, `rva+0x81a954 [invalid_parameter.cpp:237]` <- `IDebugLog.cpp:131` <- `Utilities.cpp:528`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ErrOutput::vShow` (`src/OBSE/Utilities.cpp:512-527`) formats compiler diagnostics once into `msgText[0x1000]` and passes `msgText` to `ShowError` / `ShowWarning` (`src/OBSE/ScriptUtils.cpp:28-40`). Under `#if OBLIVION`, both callbacks invoke `Console_Print(msg)` (`vsnprintf` in `src/OBSE/GameAPI.cpp:35`) and `_MESSAGE(msg)` (`vsprintf_s` in `src/OBSE/common/IDebugLog.cpp:128`) without a `"%s"` format string. Any compiler error or warning containing `%`—including the valid OBSE modulo operator `"%"`/`"%="` in `kError_InvalidOperands` (`ScriptUtils.cpp:2454`) or `%s`/`%n` in script tokens (`Commands_Script.cpp:595`, `ScriptUtils.cpp:2727,2755`)—causes an immediate `0xC0000409` UCRT invalid-parameter fastfail or `0xC0000005` wild-pointer dereference.

## Chronological Witness (`T0..T3`)
- **T0 (`src/OBSE/ScriptUtils.cpp:2454`):** Console `eval "a" % 2` hits `CompilerMessages::Show(kError_InvalidOperands, m_scriptBuf, "%")`.
- **T1 (`src/OBSE/Utilities.cpp:518-525`):** `ErrOutput::vShow` formats `msgText` containing unescaped `%` and calls `ShowError(msgText, userData)`.
- **T2 (`src/OBSE/ScriptUtils.cpp:30` -> `src/OBSE/GameAPI.cpp:35`):** `Console_Print(msg)` re-parses `msg` as a `vsnprintf` format string (`%s` -> `0xC0000005`; `%n` -> `0xC0000409`).
- **T3 (`src/OBSE/ScriptUtils.cpp:31` -> `src/OBSE/common/IDebugLog.cpp:128`):** `_MESSAGE(msg)` re-parses `msg` via `vsprintf_s`, triggering `0xC0000409` fastfail on invalid/trailing `%`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe`, open the console (`~`), and run `eval "a" % 2` (or `SetEventHandler "OnHit" Main "%s%s%s%s%s%s%s%s"::player`).
2. **Confirming Oracle:** Immediate `0xC0000409` fastfail or `0xC0000005` crash inside `Console_Print` / `IDebugLog::Log`.

## Proposed Fix & Ripple Surface
- Change `ShowError` and `ShowWarning` (`src/OBSE/ScriptUtils.cpp:30-37`) to call `Console_Print("%s", msg);` and `_MESSAGE_D(msg);` (or `_MESSAGE("%s", msg);`), and audit remaining `Console_Print` / `_MESSAGE` call sites in `src/OBSE/` for non-literal first arguments.

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-03` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
