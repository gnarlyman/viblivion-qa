# S-210: OBSE `Eval_Integer` 64-bit signed modulo traps with unhandled `0xC0000095` (`EXCEPTION_INT_OVERFLOW`) on `INT64_MIN % -1`

| Field | Value |
|---|---|
| **ID** | `S-210` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-011` (`OBSE_RUNTIME`, `X64_PORT_ABI`, `BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-194`](../G-194/README.md)** (confirmed `0xC0000095` `EXCEPTION_INT_OVERFLOW` in `vib_run_20`, Build `#1`, `guard_heap=1`, `eval (0 - (2 ^ 63)) % -1`, `rva+0x4b142c [ScriptUtils.cpp:317]`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In 32-bit x86 builds, `SInt64` modulo (`l % r`) compiled to MSVC's `__allrem` software helper, which did not raise `#DE` on `INT64_MIN % -1`. On Windows x64, `Eval_Integer` (`src/OBSE/ScriptUtils.cpp:308-318`) converts `double` operands via `cvttsd2si`—which yields `INT64_MIN` (`0x8000000000000000`) for exact `-2^63` as well as any out-of-range `double` (`>= 2^63`, `<= -2^63`, `Inf`, `NaN`)—and executes hardware signed 64-bit `idiv` guarded only by `if (r != 0)`. When `l == INT64_MIN && r == -1`, `idiv` raises unhandled `0xC0000095` (`EXCEPTION_INT_OVERFLOW`).

## Chronological Witness (`T0..T3`)
- **T0:** Console or OBSE script evaluates `(0 - (2 ^ 63)) % -1` or `(2 ^ 63) % -1`.
- **T1 (`src/OBSE/ScriptUtils.cpp:301`):** `pow(2.0, 63.0)` produces `9223372036854775808.0`.
- **T2 (`src/OBSE/ScriptUtils.cpp:310-311`):** `lh->GetNumber()` converts via `cvttsd2si` to `SInt64` `INT64_MIN`; `rh->GetNumber()` converts to `-1`.
- **T3 (`src/OBSE/ScriptUtils.cpp:316-317`):** `r != 0` passes and `l % r` traps with unhandled `0xC0000095`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe`, load any save or `coc TestingHall`.
2. Open console and execute: `eval (0 - (2 ^ 63)) % -1`.
3. **Confirming Oracle:** Immediate `0xC0000095` (`EXCEPTION_INT_OVERFLOW`) crash in `Eval_Integer`.
4. **Falsifying Oracle:** Clean evaluation to `0` or script error message without process crash.

## Proposed Fix & Ripple Surface
- Guard `kOpType_Modulo` in `Eval_Integer` (`src/OBSE/ScriptUtils.cpp:316`): if `l == INT64_MIN && r == -1`, return `ScriptToken::Create(0.0)` without executing `l % r`.
- Audit sibling shift arms (`ScriptUtils.cpp:325-328`, `kOpType_LeftShift`/`kOpType_RightShift`) for out-of-range shift counts (`r < 0 || r >= 64`) and `kOpType_ModuloEquals` (`%=`).

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
