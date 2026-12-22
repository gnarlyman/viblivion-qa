# S-12: TelekinesisEffect::pRef raw TESObjectREFR* never cleared on ~TESObjectREFR or Finish() (UAF)

| Field | Value |
| --- | --- |
| **ID** | `S-12` |
| **Domain** | Game Issue (`viblivion`) / Magic & Save Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1c` / `PKT-effects-04` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — `vib_run_13803`/`13806` exited `0` under `--guard-heap 1`; `Activate player` defers delete and `coc TestingHall` ticks ~29 frames before `pcb`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/TelekinesisEffect.h:71; src/Oblivion/Magic/TelekinesisEffect.cpp:39-45,72-77,126-139,170-179,223`
- TelekinesisEffect holds raw TESObjectREFR* pRef with zero IncRefCount/DecRefCount calls and no destructor. ~TESObjectREFR clears InterfaceManager::pTelekinesisRef only, leaving TelekinesisEffect::pRef dangling for SaveGame:131 (GetFormID()) and Update:223. Finish() also never nulls pRef.

## Chronological Witness (`T0..Tk`)

- T0: Drop non-persistent item R (0xFFxxxxxx) and cast Telekinesis on R (`Start:42` stores raw pRef = R).
- T1: Destroy/pick up R while TelekinesisEffect remains on ActiveEffectList.
- T2: Run `save tele_uaf` (or step into Update:223) before effect prune.
- T3: SaveGame:131 reads freed pRef->GetFormID() -> 0xC0000005 under --guard-heap 1.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Launch Oblivion64.exe --guard-heap 1; cast Telekinesis on dropped item, pick up/delete item, run `save tele_uaf` -> 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Clear TelekinesisEffect::pRef in ~TESObjectREFR / ReferDestructorNullOut and null pRef in Finish(), or track by FormID/NiPointer.
- `HORIZONTAL_SIBLING` `src/Oblivion/AI/PlayerCharacter.h` — PlayerCharacter::pGrabbedObject is also a raw TESObjectREFR*.
