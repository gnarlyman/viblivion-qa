# S-61: `TESSaveLoadGame::RetrieveSaveGameData` Negative-Length `strncpy` Stack Smash on Load/Save Menu Open

| Field | Value |
|---|---|
| **ID** | `S-61` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN_REPRO_DEFERRED** — 1 attempt (`vib_run_13855`, `--guard-heap 1`, `exit=0`): `@tap esc` is not a supported `Repro.cpp` directive; needs manual Pause->Load/Save menu open or harness trigger. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::RetrieveSaveGameData` (`src/TESShared/TESSaveLoadGame.cpp:3068-3123`) parses `.ess` filenames in `Saves\` matching `"Save "`, `"-"`, `"Playing Time"`, and two commas whenever `LoadgameMenu` or `SaveMenu` opens. At `:3101-3107`, `pcPrevious` is incremented by `2` and scanned forward until `' '` without bounding against `pcLast`. If no space appears between `pcPrevious + 2` and `pcLast` (e.g., `Save 1 - A, B,Playing Time.ess`), `pcPrevious` advances past `pcLast` into `"Playing Time"`, yielding a negative `int iLevelLength = pcLast - pcPrevious` and invoking `strncpy(acLevel, pcPrevious, (size_t)iLevelLength)` (`~SIZE_MAX`), which zero-fills past the thread stack and deterministically crashes `Oblivion64.exe` (`0xC0000005`). PR `#144` fixes `:3071-3072` (`SaveLeafName`) but leaves `:3101-3112` unfixed.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESSaveLoadGame.cpp:2391`):** Console `save "Save 1 - A, B,Playing Time"` creates `Saves\Save 1 - A, B,Playing Time.ess` (`GetNextSaveNumber` passes `apLevel = nullptr`).
- **T1 (`LoadMenu.cpp:397,439` / `SaveMenu.cpp:1059,947`):** Opening Load or Save menu calls `GetSaveGameDisplayData` with non-null `char sLevel[0x100]`.
- **T2 (`TESSaveLoadGame.cpp:3088-3097`):** Comma scan sets `pcPrevious = ", B,Playing Time.ess"` and `pcLast = ",Playing Time.ess"`.
- **T3 (`TESSaveLoadGame.cpp:3101-3105`):** `pcPrevious += 2` scans for `' '` past `pcLast`, computing `iLevelLength = -8`.
- **T4 (`TESSaveLoadGame.cpp:3106`):** `strncpy(acLevel, pcPrevious, (size_t)-8)` smashes the stack (`0xC0000005`), bricking Load/Save menus while the file remains in `Saves\`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Launch `Oblivion64.exe` from any save or new game.
2. Run console command: `save "Save 1 - A, B,Playing Time"`.
3. Open `ESC` -> `Load` (or `Save`).
- **Confirming Oracle:** Immediate `0xC0000005` stack-write AV in `strncpy` inside `TESSaveLoadGame::RetrieveSaveGameData`.
- **Falsifying Oracle:** Menu opens cleanly without crash and falls back to `GetSaveGameData`.

## Proposed Fix & Ripple Surface
- Bound the `pcPrevious` advance strictly within `[pcPrevious, pcLast)` (return `false` if `pcLast - pcPrevious < 2`, advance at most to `pcLast`, and reject `iLevelLength <= 0 || iLevelLength >= (int)sizeof(acLevel)` so `GetSaveGameDisplayData` falls back to `GetSaveGameData`).
- Bound `acNumber` (`:3078-3080`), `sprintf(apLevel, ...)` (`:3108`), and `strcpy(apTotalPlayingTime, ...)` (`:3112`) to callers' `0x100`-byte buffers (`LoadMenu.cpp:424`, `SaveMenu.cpp:931`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1a-05` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
