# S-205: Global Unscoped OBSE `s_savedIPTable` & Unchecked `ScriptRunner::GetNextLine` Cross-Script OOB Heap Read / Hang

| Field | Value |
|---|---|
| **ID** | `S-205` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-011` (`OBSE_RUNTIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`Cmd_SaveIP_Execute` and `Cmd_RestoreIP_Execute` (`src/OBSE/CommandTable.cpp:32-73`) share a single zero-initialized process-wide table `s_savedIPTable[256]` with no `Script*` / `FormID` ownership tag, no valid/initialized bit, and no clear on `LoadGame` / `NewGame`. `Cmd_RestoreIP_Execute` (`:66-71`) checks only `idx < 256` before jumping `ScriptRunner` via `state->AddDataDelta(info->ip - opcodeOffset)` and overwriting its `if`-stack via `state->Restore(info)`. Because `ScriptRunner::Run` (`src/TESShared/TESScriptRunManager.cpp:133`) checks only `uiDataOffset < dataSize` while `ScriptRunner::GetNextLine` (`:610-650`) reads `4` to `8` bytes starting at `pScriptData + auiDataOffset` with zero bounds check:
1. Restoring a slot saved by another script at offset `K` where `dataSize - 3 <= K < dataSize` (e.g. `K = 62`, `dataSize = 64`) reads past the end of `pScriptData` (`0xC0000005` under `--guard-heap 1`), or jumps mid-instruction into garbage opcodes/lengths.
2. Calling `RestoreIP` on any uninitialized slot (`info->ip == 0`) resets `uiDataOffset` to `0` on every pass and hangs the main thread indefinitely.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/OBSE/CommandTable.cpp:45-51`):** Script A runs `SaveIP 1` at next-instruction offset `62`.
- **T1 (`src/OBSE/CommandTable.cpp:66-71`):** Script B (`dataSize == 64`) runs `RestoreIP 1`, setting `uiDataOffset = 62`.
- **T2 (`src/TESShared/TESScriptRunManager.cpp:133,614,648`):** `62 < 64` enters `GetNextLine`, which reads `*(SInt16*)(pData + 64)` past the 64-byte heap buffer (`0xC0000005` under `--guard-heap 1`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` with a minimal `.esp` where Script A saves IP `62` to slot `1` and Script B (`dataSize == 64`) executes `RestoreIP 1`.
2. **Confirming Oracle:** `0xC0000005` AV at `ScriptRunner::GetNextLine` (`src/TESShared/TESScriptRunManager.cpp:648`) reading past `pScriptData`.
3. **Falsifying Oracle:** `RestoreIP` rejects foreign/uninitialized slots and `GetNextLine` bounds-checks header reads across `10/10` runs.

## Proposed Fix & Ripple Surface
- Scope `SavedIPInfo` entries by `(UInt32 scriptFormID, UInt32 idx)` with an explicit `bValid` flag (or per-script table cleared on `LoadGame` / `NewGame`), validate `info->ip + 4 <= scriptObj->GetHeader()->dataSize` before applying `AddDataDelta` / `Restore`, and add bounds checks (`auiDataOffset + 4 <= dataSize`, and `+ 8` on `0x1C` ref-prefix lines) inside `ScriptRunner::GetNextLine`.

- **Audit Unit / Packet:** `AU-1D-2-1` / `PKT-w81d21-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
