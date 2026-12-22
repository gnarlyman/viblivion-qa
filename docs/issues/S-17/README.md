# S-17: ReadGlobals UInt32 dataLen underflow (~3.82B-iteration hang & uninitialized double corruption)

| Field | Value |
| --- | --- |
| **ID** | `S-17` |
| **Domain** | Game Issue (`viblivion`) / Save / Serialization (OBSE) |
| **Rule / Severity** | `PB-004` / **`MEDIUM`** |
| **Audit Unit / Packet** | `AU-1D-1` / `PKT-cosave_serialization-02` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-170`](../G-170/README.md)** (`OVERLAPS_OPEN_PR(#71)_STILL_PRESENT`; confirmed hang at frame `182` in `vib_run_13813`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/OBSE/InternalSerialization.cpp:117-148; src/OBSE/Serialization.cpp:299-309; src/OBSE/Hooks_Gameplay.cpp:56-79`
- ReadGlobals loops while (dataLen > 0) subtracting sizeof(globId) (1) and sizeof(mod) (8) without checking dataLen >= sizeof(double) or ReadRecordData's return count. A truncated 4-byte GLOB chunk underflows dataLen to 0xFFFFFFFB, spinning 3,817,748,708 iterations (gcd(9, 2^32)==1) accumulating uninitialized stack double garbage. PR #71 leaves ReadGlobals untouched.

## Chronological Witness (`T0..Tk`)

- T0 (InternalSerialization.cpp:193): Core_LoadCallback calls ReadGlobals(intfc, 4) on truncated 4-byte GLOB chunk starting with 0x00.
- T1 (InternalSerialization.cpp:120-121): Reads globId = 0x00; dataLen becomes 3.
- T2 (InternalSerialization.cpp:125-128): ReadRecordData(&mod, 8) clamps to 3 bytes (5 stack bytes uninitialized), dataLen -= 8 wraps to 0xFFFFFFFB, ModPlayerMovementSpeed corrupts s_pcSpeedModifier.
- T3 (InternalSerialization.cpp:118-129): Subsequent 0-byte reads leave globId == 0x00 on stack, spinning ~3.82B iterations (or multi-GB obse.log flood for default:).

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Place paired glob_underflow.ess + glob_underflow.obse (4-byte GLOB chunk: 00 00 00 00) in Saves/ and run `load glob_underflow` -> main-thread hang + corrupted player speed.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Require ReadRecordData return == sizeof(globId) and dataLen >= sizeof(double) && ReadRecordData == sizeof(double) before decrementing dataLen or updating modifiers.
- `HORIZONTAL_SIBLING` `src/OBSE/InternalSerialization.cpp:Core_LoadCallback/Core_PreloadCallback` — Sibling chunk deserializers ignoring ReadRecordData return count.
- `SINK_CALLSITE_SIBLING` `src/OBSE/Serialization.cpp:ReadRecordData` — Silently clamps reads past chunk EOF.
