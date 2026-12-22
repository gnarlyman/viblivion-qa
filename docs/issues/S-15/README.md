# S-15: SetHeadTrackTargetExtra(0) allocates spurious ExtraHeadingTarget(nullptr) during Revert/StopLook

| Field | Value |
| --- | --- |
| **ID** | `S-15` |
| **Domain** | Game Issue (`viblivion`) / Save & Load Symmetry (Vanilla defect) |
| **Rule / Severity** | `PB-003` / **`MEDIUM`** |
| **Audit Unit / Packet** | `AU-1C-1b` / `PKT-extradata-06` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `COVERED_BY_OPEN_PR(#144)` |
| **Status** | **COVERED_BY_OPEN_PR(#144)** — Stage-3 static proof confirmed; skip duplicate repro while PR is open |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/TESShared/ExtraDataList.cpp:4053, 5063-5072, 1141-1150; src/TESShared/TESScriptFunctions.cpp:7016`
- SetHeadTrackTargetExtra's final `else` branch lacks `if (apRef)`, so calling SetHeadTrackTargetExtra(0) on an actor without EXTRA_HEAD_TRACK_TARGET allocates and attaches ExtraHeadingTarget(nullptr) and writes 5 spurious bytes per actor to saves. Covered by open upstream PR new-coke/viblivion#144 (changes `else` to `else if (apRef)`); tracked here until #144 merges.

## Chronological Witness (`T0..Tk`)

- T0: Load any save (REVERT_BEFORE calls SetHeadTrackTargetExtra(0) on every reverted actor) or run `<NPC>.StopLook`.
- T1: Actors lacking EXTRA_HEAD_TRACK_TARGET hit `else AddExtra(new ExtraHeadingTarget(0))`.
- T2: Next `save` serializes spurious 5-byte EXTRA_HEAD_TRACK_TARGET (0x00000000) chunks.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Skip duplicate repro on main while PR #144 is open; re-verify closed after #144 merges (or reopen if #144 closes unmerged).

## Proposed Fix Direction & Ripple Surface

- **Fix:** Covered by new-coke/viblivion#144 (`else if (apRef)`).
- `SINK_CALLSITE_SIBLING` `src/TESShared/TESScriptFunctions.cpp:7016` — StopLook also triggers SetHeadTrackTargetExtra(0).
