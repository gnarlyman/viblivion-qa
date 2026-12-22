# S-68: Unbounded `MAX_PATH` (`char[260]`) Stack Buffer Overflows in `BuildSaveGameList`, `ConvertPCSaveGames`, and `SaveStats::PrintStats`

| Field | Value |
|---|---|
| **ID** | `S-68` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-005` (`BUFFER_ARITHMETIC`, `X64_PORT_ABI`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::BuildSaveGameList` (`src/TESShared/TESSaveLoadGame.cpp:5773-5783`), `TESSaveLoadGame::ConvertPCSaveGames` (`7351-7354`), and `SaveStats::PrintStats` (`718-722`) concatenate `BSUtilities::pPersonalPath`, `sLocalSavePath.uValue.str`, and `WIN32_FIND_DATAA::cFileName` (or `.txt`/`.ess` suffixes) into fixed `char[260]` stack buffers using unbounded `lstrcpyA`, `lstrcatA`, and `sprintf`. Open PR `#144` fixes `GenerateSaveGameFileName:4865` and `PrepForLoadSave:2535-2558` (also overlapping `PKT-au1a1a-02`; `Main.cpp` sites are tracked in `S-52`), leaving `BuildSaveGameList`, `ConvertPCSaveGames`, and `SaveStats::PrintStats` vulnerable to deterministic `/GS` stack buffer overruns (`0xC0000409`).

## Chronological Witness (`T0..Tk`)
- `T0` (`LoadMenu.cpp:383-389`, `MainMenu.cpp:487`): Main/Load/Save Menu initialization invokes `ConvertPCSaveGames()` and `BuildSaveGameList()`.
- `T1` (`TESSaveLoadGame.cpp:5773-5783`): `BuildSaveGameList` runs unbounded `lstrcpyA`/`lstrcatA` into `szSearchFilename[260]` and `sprintf(sFileNameAndPath, "%s%s%s", ...)` into `sFileNameAndPath[260]`.
- `T2` (`TESSaveLoadGame.cpp:7341-7354`): `ConvertPCSaveGames` enumerates relative `"XBoxSaves\\*.*"` and runs `sprintf(acDest, "%s%s%s.ess", BSUtilities::pPersonalPath, sLocalSavePath.uValue.str, kFind.cFileName)` into `char acDest[260]`, overflowing 260 bytes even on default Windows without `LongPathsEnabled`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Create `<GameDir>\XBoxSaves\` with a 16-byte dummy file whose filename is 220 `a` characters (valid `< 260`-char full path on default Windows; do not edit `Oblivion.ini`).
2. Launch `Oblivion64.exe` and click **Load** at the Main Menu.
3. **Confirming Oracle:** Immediate `0xC0000409` (`/GS` stack buffer overrun) in `TESSaveLoadGame::ConvertPCSaveGames` (and in `BuildSaveGameList:5783` when a 220-char `.ess` is present under `Saves\` with `LongPathsEnabled=1`). Remove temporary `XBoxSaves\` afterward.

## Proposed Fix & Ripple Surface
Replace fixed `char[260]` + `lstrcpyA`/`lstrcatA`/`sprintf` in `BuildSaveGameList`, `ConvertPCSaveGames` (moving `acBuffer[0xAA000]` to heap/`std::vector<char>` as well), and `SaveStats::PrintStats` with `std::string` or bounded `snprintf` length checks matching PR `#144`.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-05` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
- **Cross-Reference:** Sibling `PrepForLoadSave:2520` tracked separately in `[`S-58`](../S-58/README.md)` (`COVERED_BY_OPEN_PR(#144)`); `SaveStats::PrintStats:718-722` also referenced in `[`S-72`](../S-72/README.md)`.
