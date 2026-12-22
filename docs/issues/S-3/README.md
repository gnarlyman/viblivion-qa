# S-3: ExtraDataList::InitLoadGame omits RemovePoison() on unresolved ExtraPoison FormID

| Field | Value |
| --- | --- |
| **ID** | `S-3` |
| **Domain** | Game Issue (`viblivion`) / Save & Load Swizzle (Vanilla defect) |
| **Rule / Severity** | `PB-003` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1b` / `PKT-extradata-01` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **PROMOTED -> [`G-168`](../G-168/README.md)** (confirmed runtime `0xC0000005` in `vib_run_13800`, Build `#355`) |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/TESShared/ExtraDataList.cpp:5955-5965, 1046-1054, 4535-4542, 5051-5058`
- LoadGame stores numeric poison FormID in ExtraPoison::pPoison via SetPoison((AlchemyItem*)(uintptr_t)id). InitLoadGame only calls SetPoison(ppoison) if lookup succeeds, omitting else RemovePoison(). Unloaded .esp leaves nullptr (SaveGame:1051 crashes at 0x0); deleted/type-changed active record leaves raw integer FormID (crashes on hover, attack, and SaveGame).

## Chronological Witness (`T0..Tk`)

- T0: Apply mod-added poison (ALCH) to a weapon and save.
- T1: Disable mod .esp (or remove ALCH record) and load save.
- T2: InitLoadGame gets nullptr from GetFormByNumericID and leaves EXTRA_POISON attached with 0x0 or raw FormID.
- T3: Hover weapon, attack, or `save` -> deterministic 0xC0000005 at ExtraDataList.cpp:1048.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe (no --guard-heap needed): apply minimal .esp poison to weapon, save, disable .esp, reload, and save -> 0xC0000005 AV.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Add `else RemovePoison();` in ExtraDataList::InitLoadGame:5960 (matching sibling ExtraReferencePointer 5 lines above) and null-guard SaveGame:1048.
- `HORIZONTAL_SIBLING` `src/TESShared/ExtraDataList.cpp:1362,1751` — AddExtraCopy and Save also assume non-null ExtraPoison::pPoison.
