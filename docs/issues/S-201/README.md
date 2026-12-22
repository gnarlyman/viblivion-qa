# S-201: OBSE v_ExtractArgsEx Unbounded kParamType_String memcpy Overflows 256-Byte Command Stack and Struct Buffers

| Field | Value |
|---|---|
| **ID** | `S-201` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `OBSE_RUNTIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Whereas `OBSEHooks::ResolveStringArg` (`src/OBSE/GameAPI.cpp:335`) clamps `$strVar` copies to `len < 0x100` for `Script::ParseParameters`, `v_ExtractArgsEx` (`src/OBSE/GameAPI.cpp:367-391`, `case kParamType_String`) executes two unbounded `memcpy` calls into `char* out`: `memcpy(out, scriptData, len)` (`:377`) on `UInt16` bytecode strings and `memcpy(out, resolved, resolvedLen)` (`:386`) on resolved `$strVar` strings. Seven OBSE command paths (`SetName`, `CompareName`, `ModName`, `AppendToName`, `PathFunc_Execute`, `ChangeObjectValue_Execute` in `Commands_Inventory.cpp`, and `ChangeNthEffectItem_Execute` in `Commands_Magic.cpp`) pass fixed `char[256]` stack or struct buffers to `ExtractArgsEx`, overflowing the stack or adjacent `TESForm*`/`Script*` pointers whenever a literal or `$strVar` reaches `>= 256` bytes.

## Chronological Witness (`T0..T3`)
- **T0:** OBSE script creates a 480-byte `string_var s` and calls `player.SetName "$s"`.
- **T1 (`Commands_Inventory.cpp:2435-2437`):** `Cmd_SetName_Execute` passes `char string[256]` to `ExtractArgsEx`.
- **T2 (`GameAPI.cpp:382-387`):** `v_ExtractArgsEx` resolves `"$s"` and copies 481 bytes into `string[256]`.
- **T3:** Stack cookie and frame are smashed -> `0xC0000409` crash.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1` with a minimal `.esp` executing `let s := sv_Construct "%240.0f%240.0f" 1 1` followed by `player.SetName "$s"`.
- **Confirming Oracle:** Deterministic `0xC0000409` stack overrun crash in `Cmd_SetName_Execute`.
- **Falsifying Oracle:** `v_ExtractArgsEx` bounds writes to `< 256` bytes with zero stack corruption.

## Proposed Fix & Ripple Surface
- Clamp `kParamType_String` bytecode and `ResolveStringArgument` copies in `v_ExtractArgsEx` (and `Script::ParseParameters` at `TESScript.cpp:1732`) to caller buffer capacity (`0xFF` bytes + NUL for 256-byte buffers, or pass explicit buffer sizes).

- **Audit Unit / Packet:** `AU-1D-2-1` / `PKT-w81d21-02` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
