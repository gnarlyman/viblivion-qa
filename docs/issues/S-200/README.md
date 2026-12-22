# S-200: OBSE ExtractFormattedString Unbounded sprintf Stack Overflow, Unescaped %z Format-String Injection, and Trailing-% Out-of-Range Crash

| Field | Value |
|---|---|
| **ID** | `S-200` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `OBSE_RUNTIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-191`](../G-191/README.md)** (confirmed `0xC0000409` in `vib_run_17`, Build `#1`, `guard_heap=1`, `PrintToConsole "%20000.0f" 1`, `rva+0x810dc5 [gs_report.c:220]` / `Commands_Console.cpp:46`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In integrated x64 OBSE (`src/OBSE/GameAPI.cpp:635-935`), `ExtractFormattedString` formats script/console strings into caller-owned `char[kMaxMessageLength]` (`0x4000`) stack buffers across 26 commands (`PrintToConsole`, `sv_Construct`, `MessageEX`, `SetNameEx`, etc.):
1. Line 929 calls unbounded `sprintf(buffer, fmtString.c_str(), f[0]..f[19])` after checking only unexpanded `fmtString.length()`, overflowing the 16 KB stack buffer on width specifiers like `"%20000.0f"`.
2. Line 648 calls `fmtString.at(strIdx + 1)` without checking `strIdx + 1 < fmtString.length()`, throwing uncaught `std::out_of_range` on any trailing `'%'`.
3. Lines 654-667 (`%z`/`%Z`) insert `StringFromStringVar(strID)` into `fmtString` without `ConvertLiteralPercents` or advancing `strIdx`, enabling C format-string injection (`%s` -> `0xC0000005` AV, `%20000f` -> stack smash).
4. Lines 894 and 918 write `f[argIdx++]` without `< maxArgs` (`20`) bounds checks, `ExtractFormatStringArgs` (`:972`) lacks a `numArgs < fmtStringPos + 1` underflow guard, and `ShowCompilerError` (`:1204-1205`) passes `errorHeader` directly as `fmt` to `Console_Print` and `_MESSAGE`.

## Chronological Witness (`T0..T2`)
- **T0 (`Commands_Console.cpp:34`):** `PrintToConsole "%20000.0f" 1` allocates `char buffer[0x4000]` on stack.
- **T1 (`GameAPI.cpp:912-925`):** `fmtString` (`"%20000.0f"`, len 9) passes `< 0x3FFE` check with `f[0] = 1.0`.
- **T2 (`GameAPI.cpp:929`):** `sprintf` writes 20,001 bytes into `buffer[16384]` -> `0xC0000409` `/GS` crash.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Open console in `Oblivion64.exe` and execute `PrintToConsole "%20000.0f" 1` or `PrintToConsole "100%"`.
- **Confirming Oracle:** Immediate `0xC0000409` stack overrun crash or `std::out_of_range` abort.
- **Falsifying Oracle:** Commands clamp/handle inputs cleanly without crashing.

## Proposed Fix & Ripple Surface
- Replace `sprintf` with `_snprintf_s`/`snprintf(buffer, kMaxMessageLength, ...)`; guard `strIdx + 1 < fmtString.length()` before indexing; escape `%` via `ConvertLiteralPercents` and advance `strIdx` on `%z`/`%Z` (and `%k`/`%K`); bound `argIdx < maxArgs` and `numArgs >= fmtStringPos + 1`; pass `"%s", errorHeader` in `ShowCompilerError`.

- **Audit Unit / Packet:** `AU-1D-2-1` / `PKT-w81d21-01` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
