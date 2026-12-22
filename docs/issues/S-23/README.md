# S-23: ExpressionEvaluator::ConvertDefaultArg unbounded strcpy overflows fixed 256/512-byte stack buffers

| Field | Value |
| --- | --- |
| **ID** | `S-23` |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Stack Buffer Overflow |
| **Rule / Severity** | `PB-004` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-runtime_eval-02` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-169`](../G-169/README.md)** (confirmed runtime `0xC0000409` in `vib_run_13808`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/ExpressionEvaluator.cpp:406-417; src/OBSE/Hooks_Script.cpp:252-258; src/OBSE/Commands_Script.cpp:154-164`
- ConvertDefaultArg copies arbitrary-length OBSE string expressions into variadic char* out using raw strcpy(out, str) (silencing C4996) with no capacity parameter. Handlers such as GetVariable/HasVariable pass char varName[256] on the stack -> deterministic /GS 0xC0000409 stack overflow.

## Chronological Witness (`T0..Tk`)

- T0: OBSE script or eval console builds/passes string >= 256 bytes to GetVariable/HasVariable.
- T1 (Hooks_Script.cpp:252-258): ExtractArgsOverride dispatches to ExtractDefaultArgs -> ConvertDefaultArg.
- T2 (ExpressionEvaluator.cpp:412): strcpy(out, str) overwrites char varName[256] and stack cookie -> 0xC0000409.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standalone Oblivion64.exe console: `eval HasVariable "<270-char literal>" CharacterGen` -> deterministic /GS 0xC0000409.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Replace strcpy with bounded copy and audit/size all kParamType_String stack buffers across Commands_*.cpp.
- `SINK_CALLSITE_SIBLING` `src/OBSE/Commands_{Actor,Creature,Magic,Quest,Script,Game,MiscForms}.cpp` — 25+ kParamType_String handlers passing fixed char[256]/char[512] stack buffers.
