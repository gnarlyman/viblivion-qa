# S-4: HighProcess::RemoveHeadTrackTarget never clears EXTRA_HEAD_TRACK_TARGET (UAF in SaveGame)

| Field | Value |
| --- | --- |
| **ID** | `S-4` |
| **Domain** | Game Issue (`viblivion`) / Raw Pointer Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1b` / `PKT-extradata-04` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **PROMOTED -> [`G-167`](../G-167/README.md)** (confirmed runtime `0xC0000005` in `vib_run_13797` `#355` AND `vib_run_13799` PR `#144` `#349`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/AI/ProcessLists.cpp:3573-3576; src/Oblivion/AI/HighProcess.cpp:1122-1133; src/TESShared/ExtraDataList.cpp:1141-1150`
- Script/console `Look <target>` stores raw TESObjectREFR* in ExtraHeadingTarget::pheadingtarget. ReferDestructorNullOut only calls HighProcess::RemoveHeadTrackTarget for HIGH actors (i < 1), and RemoveHeadTrackTarget only clears HeadTrackingTargets[0..4] — never EXTRA_HEAD_TRACK_TARGET on ANY actor. PR #144 fixes SetHeadTrackTargetExtra(0) null allocation only, leaving this UAF intact.

## Chronological Witness (`T0..Tk`)

- T0: `player.placeatme 00023794 1` next to persistent NPC.
- T1: `<NPC>.Look <spawned_ref>` stores raw pointer in EXTRA_HEAD_TRACK_TARGET.
- T2: `coc TestingHall` then `pcb` frees spawned_ref via UnLoadAllTempData.
- T3: `save uaf_headtrack` calls pheadingtarget->GetFormID() on freed memory -> 0xC0000005 under --guard-heap 1.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1; execute T0..T3 console sequence -> immediate 0xC0000005 AV in ExtraDataList::SaveGame.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Scrub EXTRA_HEAD_TRACK_TARGET matching deletedRef across all process lists (0..3) during teardown alongside PR #144.
- `HORIZONTAL_SIBLING` `src/Oblivion/AI/MobileObject.cpp:1041` — Player RemoveHeadTrackTarget call also skips EXTRA_HEAD_TRACK_TARGET.
