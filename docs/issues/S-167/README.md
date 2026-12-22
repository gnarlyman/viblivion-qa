# S-167: HighProcess::RunDetection and AI debug-print paths overflow 300-byte stack buffers via unbounded sprintf of GetFullName()

| Field | Value |
|---|---|
| **ID** | `S-167` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESFullName::SetFullName` (`src/TESShared/TESFullName.h:43`) stores arbitrary-length `BSStringT<char>` names from `.esp` `FULL` subrecords, `SetActorFullName` (`src/TESShared/TESScriptFunctions.cpp:7323`), or integrated x64 OBSE `SetName`. Seven sites in `src/Oblivion/AI/HighProcess.cpp` format one or two unbounded `GetFullName()` strings into fixed 300-byte stack buffers (`char string[300]`) using unbounded `sprintf`. Critically, `HighProcess::RunDetection` (`HighProcess.cpp:10946-10948`) executes unconditionally during normal gameplay (no console selection or debug mode required) whenever an NPC speaks a `DT_DETECTION` comment, corrupting the stack and triggering an immediate MSVC x64 `/GS` `0xC0000409` crash when combined actor and target names exceed ~285 bytes.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESFullName.h:43`, `src/TESShared/TESScriptFunctions.cpp:7323`):** `SetFullName` assigns >= 170-byte names on an NPC and `pPlayer` (or a >= 290-byte name via `.esp` `FULL` / OBSE `SetName`).
- **T1 (`src/Oblivion/AI/HighProcess.cpp:10942-10945`):** An un-alarmed, non-fleeing, out-of-combat `HighProcess` NPC detects `pTarget` with a non-empty `DT_DETECTION` topic.
- **T2 (`src/Oblivion/AI/HighProcess.cpp:10946-10948`):** `sprintf(string, "%s sees %s at %d ", apActor->GetFullName(), pTarget->GetFullName(), elevel)` writes > 300 bytes past `char string[300]`.
- **T3 (`src/Oblivion/AI/HighProcess.cpp:10951`):** `/GS` stack cookie verification faults with `0xC0000409` (`STATUS_STACK_BUFFER_OVERRUN`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe` from any save near an un-alarmed NPC (e.g., `coc ICWaterfront`).
2. In console, set 170-char names on `player` and a nearby NPC via `SetActorFullName`, then clear console selection.
3. Close console and sneak in front of the NPC until a `DT_DETECTION` comment runs.
- **Confirming Oracle:** Immediate `0xC0000409` crash in `HighProcess::RunDetection`.
- **Falsifying Oracle:** `DT_DETECTION` comment executes cleanly with 340+ combined name bytes without stack fault.

## Proposed Fix & Ripple Surface
Replace `sprintf(string, ...)` with `snprintf(string, sizeof(string), ...)` across all seven `char string[300]` sites in `src/Oblivion/AI/HighProcess.cpp` (`8455`, `9523`, `9551`, `9750`, `9893`, `9935`, `10947`) and audit sibling `Interface::PrintLine` buffers in `MiddleHighProcess.cpp` and `LowProcess.cpp`.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpb-10` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Cross-Reference:** Consolidated with `PKT-w81c5bl-03` (all 4 AI process tiers' `char string[300]` `sprintf(GetFullName())` stack overflows; `HighProcess::RunDetection:10947` requires no console selection).
