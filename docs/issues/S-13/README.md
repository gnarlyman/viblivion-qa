# S-13: MagicModelHitEffect stores unterminated binary blob in pFilename -> OOB ReleaseModel read & leak

| Field | Value |
| --- | --- |
| **ID** | `S-13` |
| **Domain** | Game Issue (`viblivion`) / Save & Load Type Confusion (Vanilla defect) |
| **Rule / Severity** | `PB-003` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1c` / `PKT-effects-05` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`NONE`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/MagicModelHitEffect.cpp:121-186; src/Oblivion/AI/ProcessLists.cpp:2559-2564`
- LoadGame(ActiveEffect*, TESObjectREFR*) stores `[UInt16 isize][raw NiControllerManager bytes]` in `const char* pFilename`. When `!bvalid` (missing/unattached target), LoadGame() skips FinishInitLoadGame, leaks `pfileName`, and returns false; ProcessLists immediately deletes it, and ~MagicModelHitEffect passes the raw binary buffer to ReleaseModel (OOB read in ModelMap::GetAt when isize >= 257 & (isize & 0xFF) != 0, or leaks buffer when (isize & 0xFF) == 0).

## Chronological Witness (`T0..Tk`)

- T0: Save contains standalone MagicModelHitEffect with controller state (isize >= 257, (isize & 0xFF) != 0, no NUL bytes) targeting unattached/missing ref.
- T1: LoadGame() sets bvalid=false, allocates pfileName, stores binary blob in pFilename, returns false.
- T2: ProcessLists::LoadGame:2563 deletes ptempeffect -> ~MagicModelHitEffect passes binary blob to ModelLoader::ReleaseModel.
- T3: ModelMap::GetAt scans past isize+2 buffer -> 0xC0000005 under --guard-heap 1 (and pfileName always leaks).

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1 with crafted/missing-target MagicModelHitEffect save -> OOB read AV in ModelMap::GetAt (or --guard-heap 2 GuardHeap.log leak).

## Proposed Fix Direction & Ripple Surface

- **Fix:** Store controller load buffer in a separate member pointer freed via g_formHeap.Free, free pfileName on `!bvalid`, and align GetSaveSize/SaveGame length widths.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/MagicModelHitEffect.cpp:58,70` — GetSaveSize uses UInt32 strlen while SaveGame truncates to UInt8 clength.
