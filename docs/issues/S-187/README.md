# S-187: ProcessLists::PrintLists Stack Buffer Overflow via Unbounded sprintf (`swdp` / `ShowWhoDetectsPlayer`)

| Field | Value |
|---|---|
| **ID** | `S-187` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ProcessLists::PrintLists(bool bdetection)` (`src/Oblivion/AI/ProcessLists.cpp:904-953`), exposed directly to the standalone console as `ShowWhoDetectsPlayer` / `swdp` (`TESScriptFunctions.cpp:4542-4547, 12135`), formats `pActor->GetFullName()` into `char acBuffer[300]` via unbounded `sprintf(acBuffer, "%s detects the player ", pActor->GetFullName())` at lines 938 and 946. Any detecting or combat-targeting actor whose `TESFullName` is `>= 280` bytes (`.esp` `FULL` subrecord or integrated OBSE `SetName`) writes `>= 301` bytes into `acBuffer[300]` and triggers a deterministic `/GS` stack smash (`0xC0000409`).

## Chronological Witness (`T0..Tk`)
1. **T0 (`ProcessLists.cpp:906`):** An enabled NPC in the cell has a 350-byte `FULL` name.
2. **T1 (`ProcessLists.cpp:931-943`):** The NPC detects (`GetDetectionLevelValue(pPlayer) >= 3`) or enters combat targeting `pPlayer`.
3. **T2 (`TESScriptFunctions.cpp:4544`):** Console `swdp` invokes `g_processManager.PrintLists(true)`.
4. **T3 (`ProcessLists.cpp:938, 946`):** Unbounded `sprintf` writes 371 bytes into `char acBuffer[300]`, crashing with `0xC0000409`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp` giving a `TestingHall` NPC a 350-byte `FULL` name.
- **Steps:** `coc TestingHall`, stand visible in front of the NPC (or attack once), and run console `swdp`.
- **Pass/Fail Oracle:** Confirm `0xC0000409` `/GS` abort in `ProcessLists::PrintLists`; falsified if output truncates safely without crashing.

## Proposed Fix & Ripple Surface
- Replace both `sprintf` calls at `ProcessLists.cpp:938` and `:946` with `snprintf(acBuffer, sizeof(acBuffer), "%s detects the player ", pActor->GetFullName())`.
- Verify `SendInitFlowMessage` at `ProcessLists.cpp:950` uses `vsnprintf` / bounded formatting (sibling class to `G-174`, `G-188`, `S-146`).

- **Audit Unit / Packet:** `AU-1C-5-3` / `PKT-w81c5pl-08` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
