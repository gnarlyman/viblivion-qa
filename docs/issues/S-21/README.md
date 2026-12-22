# S-21: 16-bit string length truncation desyncs ARVR records and truncates STVR records at >= 65,536 B

| Field | Value |
| --- | --- |
| **ID** | `S-21` |
| **Domain** | Game Issue (`viblivion`) / Save / Serialization (OBSE) |
| **Rule / Severity** | `PB-004` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-cosave_serialization-06` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `COVERED_BY_OPEN_PR(#71)` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`COVERED_BY_OPEN_PR(#71)`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/ArrayVar.cpp:1169-1171, 1184-1186; src/OBSE/StringVar.cpp:41-48, 314-316, 469-478`
- ArrayVarMap::Save writes static_cast<UInt16>(str.length()) followed by full untruncated str.length() payload (permanent ARVR stream desync at >= 65,536 B). StringVar::GetCString() narrows multibyte_len to UInt16, silently truncating STVR saves and PluginAPI::GetStringWithSize. Covered by open PR #71.

## Chronological Witness (`T0..Tk`)

- T0: OBSE script builds 65,540-byte persistent string_var and saves it in array_var.
- T1 (ArrayVar.cpp:1169-1186): Writes UInt16 len = 4 + 65,540 payload bytes; StringVarMap::Save writes wrapped len = 5.
- T2 (ArrayVar.cpp:1361-1364): Reload consumes 4 bytes and parses remainder of string as element keys/types/lengths.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Skipped on main while PR #71 is open. Minimal .esp storing 65,540-byte string in persistent StringMap/Array, save, reload -> stream desync / truncation.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Widen StringVar::GetCString() length to UInt32 and bump STVR (v2) / ARVR (v3) to 32-bit string lengths (as in PR #71).
- `HORIZONTAL_SIBLING` `src/OBSE/StringVar.h:GetCString` — Update declaration and multibyte_len width consistency.
