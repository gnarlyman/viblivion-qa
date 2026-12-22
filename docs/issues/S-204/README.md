# S-204: OBSE `ExtractArgsOverride::s_stack` Leak & Dangling `TESObjectREFR*` UAF on `Return` / Script Error

| Field | Value |
|---|---|
| **ID** | `S-204` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-011` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `OBSE_RUNTIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
OBSE compiler-override blocks (`begin _gamemode`, `begin _onactivate`, etc.) inject `@PushExecutionContext` at block entry (`src/OBSE/Hooks_Script.cpp:136-141`) and `@PopExecutionContext` only at `end` (`:144-149`). `PushContext` (`:164-174`) allocates an `ExecutingScriptContext` containing raw `TESObjectREFR*` pointers (`callingRef`, `containerRef`) onto `ExtractArgsOverride::s_stack`. When an overridden block exits early via `Return` (`FLOW_RETURN`, `src/TESShared/TESScriptRunManager.cpp:149-150`) or aborts on a command evaluation failure (`:153-159`), `@PopExecutionContext` is skipped permanently and `OBSEHooks::LoadGame`/`NewGame` (`src/OBSE/obse.cpp:117-156`) never clear `s_stack`. This leaks heap `ExecutingScriptContext` allocations every frame in `begin _gamemode` blocks with early `Return` guards and leaves freed `TESObjectREFR*` pointers exposed to `GetExecutingScriptRefr()` (`Hooks_Script.cpp:57-61`) and `ExtractArgsOverride::ExtractFormattedString` (`:237-250`).

## Chronological Witness (`T0..Tk`)
- **T0 (`src/OBSE/Hooks_Script.cpp:164-174`):** Spawned ref `R` enters `begin _gamemode` and pushes `{callingRef = R}` onto `s_stack`.
- **T1 (`src/TESShared/TESScriptRunManager.cpp:149-150`):** Early `Return` exits `ScriptRunner::Run`, skipping `@PopExecutionContext`.
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:3250-3256`):** `LoadGame` or ref deletion frees `R`, leaving `s_stack.back()->callingRef` dangling.
- **T3 (`src/OBSE/Hooks_Script.cpp:57-61, 237-250`):** `GetCurrentContext()` returns the stale context and passes freed `R` into `ExpressionEvaluator` / script dispatch (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` containing a spawned object running `begin _gamemode / Return / end`, reload a prior save to free the spawned ref, and execute a query reading `GetExecutingScriptRefr()` / `ExtractFormattedString` outside a fresh `@PushExecutionContext`.
2. **Confirming Oracle:** `0xC0000005` AV reading freed `callingRef` from `ExtractArgsOverride::GetCurrentContext()`.
3. **Falsifying Oracle:** `s_stack` is fully unwound on `ScriptRunner::Run` exit across `10/10` runs.

## Proposed Fix & Ripple Surface
- Add an RAII unwind scope in `ScriptRunner::Run` (paired with `LoopManager::m_loops`) that records the current thread's `ExtractArgsOverride::s_stack` depth on entry and pops any un-popped frames on all exit paths (`FLOW_RETURN`, `bbadscript`, `GetNextLine` failure, normal exit), plus clear `s_stack` on `LoadGame` / `NewGame`.

- **Audit Unit / Packet:** `AU-1D-2-1` / `PKT-w81d21-05` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
