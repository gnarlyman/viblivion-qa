# S-19: StringVarMap::Load stack buffer overflow on STVR records with strLen >= 0x4000

| Field | Value |
| --- | --- |
| **ID** | `S-19` |
| **Domain** | Game Issue (`viblivion`) / Save / Serialization (OBSE) |
| **Rule / Severity** | `PB-004` / **`CRITICAL`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-cosave_serialization-04` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `COVERED_BY_OPEN_PR(#71)` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`COVERED_BY_OPEN_PR(#71)`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/StringVar.cpp:94-103, 310-318, 327, 369-376`
- StringVarMap::Load reads unchecked UInt16 strLen (0..65535) into fixed stack char buffer[kMaxMessageLength] (16,384 B) followed by buffer[strLen] = 0. StringVar::Insert/Replace and PluginAPI::SetString impose no 0x4000 cap, so legitimate OBSE scripts smash the stack on reload. Covered by open PR #71.

## Chronological Witness (`T0..Tk`)

- T0 (StringVar.cpp:94-103, Commands_String.cpp:270-285): OBSE script appends literals via sv_Insert to grow persistent string_var >= 20,000 B.
- T1 (StringVar.cpp:310-318): Save writes STVR record with UInt16 len = 20001.
- T2 (StringVar.cpp:327,374-375): Reload calls ReadRecordData(buffer, 20001) + buffer[20001] = 0, smashing 3,617 B past char[16384] -> 0xC0000409 / 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Skipped on main while PR #71 is open (recheck on merge or reopen if #71 closes unmerged). Minimal .esp script growing string_var to 20,000 B via sv_Insert, save, reload -> 0xC0000409.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Allocate deserialization buffer dynamically after validating strLen against remaining STVR chunk length and ReadRecordData return count (as in PR #71).
- `HORIZONTAL_SIBLING` `src/OBSE/Commands_String.cpp` — Audit string commands copying StringVar::GetCString() into fixed kMaxMessageLength buffers.
