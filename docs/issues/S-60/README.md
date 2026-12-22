# S-60: `TESSaveLoadGame::LoadCreatedBaseObjects` Skip Branch Desynchronizes `.ess` Stream via `TESFile::SetOffset`

| Field | Value |
|---|---|
| **ID** | `S-60` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-003` (`SAVELOAD_SYMMETRY`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `TESSaveLoadGame::LoadCreatedBaseObjects(BSFile* apFile)` (`src/TESShared/TESSaveLoadGame.cpp:2315-2357`), each entry consists of a 20-byte `FORM` header (`sizeof(FORM) == 0x14`) plus `formData.length` payload bytes. When `!pDataHandler->IsFormIDCreated(formData.iFormID)` (hit on legacy Retail v1.0–1.2.0214 `.ess` saves whose crafted potions/spells/enchantments used compile-indexed IDs `< 0xFF000000`, per `TESDataHandler.cpp:393`), line 2356 calls `pfile->SetOffset(formData.length + ioffset)`. Because it omits `+ sizeof(FORM)` (20 bytes) AND `TESFile::SetOffset` (`TESFile.cpp:1330-1362`) executes `ReadFormHeader()` (+20 bytes of tail payload) followed by `ReadChunkHeader()` (+6 bytes, or `DecompressCurrentForm()` if bit `0x40000` is set in the tail bytes), `apFile` lands at `ioffset + formData.length + 26`—6 bytes past the start of the next record/section—corrupting the rest of `LoadCreatedBaseObjects` and `LoadGlobalData`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESSaveLoadGame.cpp:2317-2320`):** `ioffset = apFile->Tell()` marks a non-`0xFF` created base object record ending at `ioffset + 20 + formData.length`.
- **T1 (`src/TESShared/TESSaveLoadGame.cpp:2325`):** `IsFormIDCreated(formData.iFormID)` returns `false` (`< 0xFF000000`).
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:2356`, `src/TESShared/TESFile.cpp:1330-1362, 945-961`):** `pfile->SetOffset(formData.length + ioffset)` seeks to `ioffset + formData.length`, parses 20 tail bytes as `FORM`, and reads 6 bytes of the next record via `ReadChunkHeader()` (or invokes `DecompressCurrentForm()`).
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:2317`):** Next record / `LoadGlobalData` reads from `ioffset + formData.length + 26` (+6 byte misalignment).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + legacy pre-1.2.0416 / sandbox `.ess` fixture (`legacy_created_test.ess`) with `0x01000800` + `0xFF000801` entries in `CreatedBaseObjects`.
- **Steps:** Place fixture in Saves folder, launch `Oblivion64.exe --guard-heap 1`, run console `load legacy_created_test`.
- **Oracle:** Confirm +6-byte header misalignment / construction failure on entry 2 and subsequent `LoadGlobalData` corruption (vs clean skip and load if falsified).

## Proposed Fix & Ripple Surface
- Replace `pfile->SetOffset(formData.length + ioffset)` at `TESSaveLoadGame.cpp:2356` with `apFile->Seek(ioffset + sizeof(FORM) + formData.length, NiFile::ms_iSeekSet)` (with overflow/EOF validation).
- Verify framing symmetry with `SaveCreatedBaseObjects` (`:2220-2295`) and audit any other `TESFile::SetOffset` calls on `.ess` streams.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
