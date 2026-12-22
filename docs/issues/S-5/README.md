# S-5: Unchecked ExtraOblivionEntry::pOblivionEntryGate dereference in SaveGame + missing teardown scrub

| Field | Value |
| --- | --- |
| **ID** | `S-5` |
| **Domain** | Game Issue (`viblivion`) / Save & Load Lifetime (Vanilla defect) |
| **Rule / Severity** | `PB-001` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1b` / `PKT-extradata-05` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed (`NONE`); queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/TESShared/ExtraDataList.cpp:1025-1034, 6004-6012`
- InitLoadGame assigns dynamic_cast<TESObjectREFR*>(GetFormByNumericID(igateID)) directly to poblivionEntry->pOblivionEntryGate without removing EXTRA_OBLIVIONENTRY on nullptr. SaveGame:1030 unconditionally executes pOblivionEntryGate->GetFormID(). Neither ~TESObjectREFR nor ReferDestructorNullOut scrubs EXTRA_OBLIVIONENTRY on gate deletion.

## Chronological Witness (`T0..Tk`)

- T0: Enter a mod-added Oblivion gate and save inside Oblivion worldspace.
- T1: Disable plugin (or delete gate ref) and load save.
- T2: InitLoadGame leaves EXTRA_OBLIVIONENTRY attached with pOblivionEntryGate == nullptr.
- T3: `save` -> immediate 0xC0000005 at ExtraDataList.cpp:1030.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe: minimal .esp gate entry save, disable .esp, reload, `save` -> 0xC0000005 (or --guard-heap 1 for deleted-gate UAF).

## Proposed Fix Direction & Ripple Surface

- **Fix:** Null-guard pOblivionEntryGate in ExtraDataList::SaveGame:1030 and remove EXTRA_OBLIVIONENTRY on failed InitLoadGame lookup (plus scrub on gate deletion).
- `HORIZONTAL_SIBLING` `src/TESShared/ExtraDataList.cpp:913` — EXTRA_REFERENCE_POINTER SaveGame also omits null check (deferred L09).
