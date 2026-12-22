# S-22: ExpressionParser::ParseArgs & ExpressionEvaluator::ExtractArgs overflow fixed 20-slot arg arrays

| Field | Value |
| --- | --- |
| **ID** | `S-22` |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Buffer Arithmetic |
| **Rule / Severity** | `PB-004` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-runtime_eval-01` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 5 attempts (`vib_run_13810`/`13815`/`13818`/`13821`/`13824`); `v5` with valid faction FormIDs `0002228F`/`00022296` compiled and exited `0`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/ExpressionEvaluator.h:6-35; src/OBSE/ExpressionEvaluator.cpp:257-276; src/OBSE/ScriptUtils.h:115-124; src/OBSE/ScriptUtils.cpp:1742-1789`
- OBSE_EXPR_MAX_ARGS sizes m_args[20] and m_argTypes[20] to 20, yet SIZEOF_FMT_STRING_PARAMS is 21 (commands declare 21..26 params). Neither ParseArgs nor ExtractArgs checks kMaxArgs, overflowing m_argTypes[20] into m_numArgsParsed and m_args[20..] into m_params / m_parent.

## Chronological Witness (`T0..Tk`)

- T0 (ScriptUtils.cpp:1742,1762): Format-string command (e.g. sv_Construct with 20 %g args = 21 total) overflows m_argTypes[20] and emits numArgs = 21.
- T1 (ExpressionEvaluator.cpp:259-268): ExtractArgs reads UInt32 numArgs = ReadByte() with zero kMaxArgs check.
- T2: Writing m_args[20] overwrites this->m_params with ScriptToken* (and >= 22 overwrites m_parent/stack) -> 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standalone Oblivion64.exe console: `Print (sv_Construct "%g%g%g%g%g%g%g%g%g%g%g%g%g%g%g%g%g%g%g%g" 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0)` -> OOB write / crash.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Raise OBSE_EXPR_MAX_ARGS >= max CommandInfo::numParams (e.g. 32+), add kMaxArgs bounds checks in ParseArgs and ExtractArgs, and assert numParams <= OBSE_EXPR_MAX_ARGS at registration.
- `HORIZONTAL_SIBLING` `src/OBSE/ParamInfos.h & src/OBSE/CommandTable.cpp` — Add registration assertion that no expression-parsed command declares numParams > OBSE_EXPR_MAX_ARGS.
- `SINK_CALLSITE_SIBLING` `src/OBSE/Commands_String.cpp & Commands_TextInput.cpp` — 25+ ExtractFormatStringArgs callers declare 21..26 params.
