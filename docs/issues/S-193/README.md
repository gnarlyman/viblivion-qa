# S-193: Unbounded `sprintf` into 300-byte stack buffers and format-string injection across `Character` crime-alarm handlers

| Field | Value |
|---|---|
| **ID** | `S-193` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Six crime-alarm methods in `src/Oblivion/AI/Character.cpp` (`AttackAlarm:1080,1090`, `MurderAlarm:1183,1191,1200`, `TrespassAlarm:1276`, `StealHorseAlarm:1388`, `StealAlarm:1501`, and `PickpocketAlarm:1553`) use unbounded `sprintf` to format 1–3 arbitrary `GetFullName()` strings into fixed `char[300]` (`0x12C`) stack buffers. `MurderAlarm:1183` and `PickpocketAlarm:1553` concatenate three actor names plus 31–44 literal bytes (overflowing at ~90–100 bytes per name), and 8 of the 9 sites pass the formatted buffer directly as `apFormat`/`apString` to variadic `SendProgramFlowMessage(string)` or `Interface::PrintLine(string)`.

## Chronological Witness (`T0..T2`)
- **T0 (`src/Oblivion/AI/Character.cpp:1102, 1515`):** Actors carry long `TESFullName` values via `.esp` `FULL` subrecords, `SetActorFullName`, or integrated x64 OBSE `SetName`.
- **T1 (`src/Oblivion/AI/Character.cpp:1080, 1090, 1183, 1191, 1200, 1276, 1388, 1501, 1553`):** Crime alarm executes unbounded `sprintf` past 300 stack bytes.
- **T2 (`src/Oblivion/Misc/SceneGraph.cpp:306`, `src/Oblivion/Interface/Interface.cpp:2015`):** Variadic sinks interpret actor-name `%` tokens as format specifiers and function epilogue terminates with `/GS` `0xC0000409`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Load a minimal `.esp` defining a playable-race NPC with a 290-byte `FULL` name (or assign 160-char names via integrated x64 OBSE `SetName`), launch `Oblivion64.exe --guard-heap 1`, and attack/kill the NPC.
- **Confirming Oracle:** `0xC0000409` `/GS` stack buffer overrun on return from `AttackAlarm` / `MurderAlarm`.
- **Falsifying Oracle:** Crime alarms with combined actor names >320 bytes execute without `0xC0000409`.

## Proposed Fix & Ripple Surface
- Replace all 9 `sprintf` calls in `Character.cpp` with `snprintf` / `_snprintf_s(..., _TRUNCATE, ...)` and pass `"%s", string` to `Interface::PrintLine` and `SendProgramFlowMessage`; apply the same fix to `HighProcess.cpp:9749-9751` and `TESNPC.cpp:1387`.

- **Audit Unit / Packet:** `AU-1C-6-1` / `PKT-w81c6a-04` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
