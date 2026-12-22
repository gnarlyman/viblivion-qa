# S-58: `TESSaveLoadGame::PrepForLoadSave` `char[260]` Stack Buffer Overflows & Unchecked `strrchr + 1`

| Field | Value |
|---|---|
| **ID** | `S-58` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#144)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
On `origin/main` (`81c0ecd`), `TESSaveLoadGame::PrepForLoadSave` (`src/TESShared/TESSaveLoadGame.cpp:2520-2589`) formats `BSUtilities::pPersonalPath + sLocalSavePath + sTempName + ".ess"` and up to 10 chained `".bak"` suffixes (+40 bytes) into fixed `char[260]` stack arrays (`sFileAndPath`, `sbackupFileAndPath`, `sbackupFileAndPath2`, `psavesDirectory`) via unbounded `strcpy`, `strcat`, and `sprintf`, smashing the stack frame (`/GS` `0xC0000409`) whenever combined length reaches 260 bytes. Line 2576 also dereferences `strrchr(apFile->pFileName, '\\') + 1` (`0x1`) if `pFileName` contains only `'/'` separators. Tracked until open PR `#144` merges; note sibling sites `BuildSaveGameList:5783`, `ConvertPCSaveGames:7354`, `Script::SaveGame:649`, and `Script::LoadGame:999` remain unfixed even in `#144`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/Misc/Main.cpp:4818-4824`):** `BSUtilities::pPersonalPath` + `sLocalSavePath` (`"Saves\\"`) occupies ~55-85 bytes.
- **T1 (`src/TESShared/TESScriptFunctions.cpp:638-656`):** Console `save <220-char-name>` passes a 220-byte `szFilename` to `SaveGame(0, szFilename, false)`.
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:2534-2535`):** `sprintf(sFileAndPath, "%s%s%s.ess", ...)` writes >= 280 bytes into `char sFileAndPath[260]`.
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:2549-2556`):** Backup loop appends up to 10 `".bak"` suffixes (+40 bytes) into `sbackupFileAndPath2[260]`, tripping `/GS` (`0xC0000409`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1`, no external fixtures.
- **Steps:** Launch `Oblivion64.exe`, `coc TestingHall`, run console `save <220 'A' chars>`.
- **Oracle:** Confirm `0xC0000409` `/GS` stack overrun in `TESSaveLoadGame::PrepForLoadSave` (vs clean path-length rejection once `#144` lands).

## Proposed Fix & Ripple Surface
- Replace fixed `char[260]` `strcpy`/`strcat`/`sprintf` assembly in `PrepForLoadSave` with `std::string` + explicit `MAX_PATH` validation (including `.bak`/`.obse` suffixes) and null-safe `\'/` separator lookup (as in PR `#144`).
- Apply paired bounds fixes to `BuildSaveGameList` (`:5773-5783`), `ConvertPCSaveGames` (`:7354`), `Script::SaveGame` (`TESScriptFunctions.cpp:638-653`), and `Script::LoadGame` (`:988-1003`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Cross-Reference:** Sibling `char[260]` `TESSaveLoadGame` overflows (`BuildSaveGameList`, `ConvertPCSaveGames`, `SaveStats::PrintStats`) tracked separately in `[`S-68`](../S-68/README.md)` (`OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`).
