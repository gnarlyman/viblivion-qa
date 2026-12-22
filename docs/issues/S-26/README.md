# S-26: ExpressionEvaluator NULL dereferences in Evaluate (invalid array) and ExtractFormatStringArgs (off-by-one)

| Field | Value |
| --- | --- |
| **ID** | `S-26` |
| **Domain** | Game Issue (`viblivion`) / OBSE Runtime / Expression Evaluator |
| **Rule / Severity** | `PB-012` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-runtime_eval-06` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-172`](../G-172/README.md)** (confirmed `0xC0000005` at `ExpressionEvaluator.cpp:812` in `vib_run_13819`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/ExpressionEvaluator.cpp:324, 337, 769-815; src/OBSE/ExpressionEvaluator.h:82-85`
- In Evaluate(), curToken is reset to NULL before switch(retnType); invalid non-zero kRetnType_Array (:794) and default: (:807) log Error() and break into curToken->Type() (:812) on NULL. In ExtractFormatStringArgs(), line 324 checks NumArgs() < fmtStringPos instead of <=, causing Arg(fmtStringPos)->GetString() on NULL at :337 and ExpressionEvaluator.h:84.

## Chronological Witness (`T0..Tk`)

- T0 (Path A): Expression runs kRetnType_Array command returning stale non-zero ArrayID.
- T1 (ExpressionEvaluator.cpp:794,812): Error() logs and breaks out of switch with curToken == NULL -> curToken->Type() -> 0xC0000005.
- T0b (Path B): Format-string command invoked with NumArgs() == fmtStringPos (e.g. 0 args for fmtStringPos==0) passes 0 < 0 -> Arg(0)->GetString() on NULL -> 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Minimal .esp OBSE script returning invalid non-zero ArrayID from Call/kRetnType_Array command (or 0-arg format-string bytecode) -> deterministic 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Change < to <= || !Arg(fmtStringPos) and guard OverriddenScriptFormatStringArgs ctor; abort Evaluate() cleanly on error branches instead of falling through with curToken == NULL.
- `HORIZONTAL_SIBLING` `src/OBSE/ExpressionEvaluator.cpp:740-825` — Audit all switch(retnType) arms and zero-init cmdResult.
- `SINK_CALLSITE_SIBLING` `src/OBSE/ExpressionEvaluator.h:80-95` — Null-guard m_eval->Arg(fmtStringPos) in OverriddenScriptFormatStringArgs ctor.
