# S-20: ArrayVarMap::Load stack buffer overflow on ARVR string keys/elements with strLength >= 0x4000

| Field | Value |
| --- | --- |
| **ID** | `S-20` |
| **Domain** | Game Issue (`viblivion`) / Save / Serialization (OBSE) |
| **Rule / Severity** | `PB-004` / **`CRITICAL`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-cosave_serialization-05` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `COVERED_BY_OPEN_PR(#71)` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`COVERED_BY_OPEN_PR(#71)`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/ArrayVar.cpp:115-122, 965-975, 1225, 1336-1340, 1360-1364`
- ArrayVarMap::Load reads unchecked UInt16 strLength (0..65535) into stack std::array<char, kMaxMessageLength> (16,384 B) followed by buffer[strLength] = 0 for both string keys and kDataType_String elements. ArrayElement::SetString enforces no cap. Covered by open PR #71.

## Chronological Witness (`T0..Tk`)

- T0 (ArrayVar.cpp:115-122): OBSE script stores 20,000-byte string in persistent array key or element.
- T1 (ArrayVar.cpp:1169-1186): Save writes UInt16 strLength = 20000 into ARVR.
- T2 (ArrayVar.cpp:1336-1340,1360-1364): Reload calls ReadRecordData(buffer.data(), 20000) + buffer[20000] = 0, smashing stack -> 0xC0000409 / 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Skipped on main while PR #71 is open. Minimal .esp script storing 20,000-byte string in persistent array_var, save, reload -> 0xC0000409.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Use dynamic validated string reader checking remaining ARVR bytes and exact ReadRecordData return count (as in PR #71).
- `HORIZONTAL_SIBLING` `src/OBSE/StringVar.cpp:StringVarMap::Load` — Identical kMaxMessageLength overflow (tracked in S-19).
