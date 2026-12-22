# S-67: `TESSaveLoadGame::GenerateSaveGameFileName` Missing `%s` for `acSuffix` Causes Infinite Collision Loop and `acSuffix[8]` / `acName` / `acPath` Stack Overflows

| Field | Value |
|---|---|
| **ID** | `S-67` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `COVERED_BY_OPEN_PR(#144)` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESSaveLoadGame::GenerateSaveGameFileName` (`src/TESShared/TESSaveLoadGame.cpp:4815-4870`) attempts to resolve `.ess` filename collisions in `do { ... } while (!bFree)` by formatting `" #%d"` into `char acSuffix[8]` (`4838`), but line `4850` passes `acSuffix` as the 8th variadic argument to a 7-specifier `sprintf` format string (`"Save %i - %s - %s, Level %i, Playing Time %02i.%02i.%02i"`), silently discarding `acSuffix`. Whenever `acPath` collides on `iTry == 0` (e.g., when a copied/renamed quicksave or backup file with header `isavegameNumber == 0` matches `Save N - ... .ess`), `acPath` never changes across iterations: the main thread spins past `iTry == 99999`, where `sprintf(acSuffix, " #%d", 100000)` writes `9+` bytes (`" #100000\0"`) past `char acSuffix[8]`, corrupting adjacent stack locals while remaining trapped in an infinite loop. Independently, `sprintf` into `acName[0x104]` (`4850`) and `acPath[MAX_PATH]` (`4865`) lacks bounds checks. Tracked while open PR `#144` remains unmerged.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/TESShared/TESSaveLoadGame.cpp:2365-2405`):** A file matching `Save 1 - ... .ess` with header `isavegameNumber == 0` exists in `Saves\`; `GetNextSaveNumber()` sets `m_iNextSaveNumber = 1`.
- **T1 (`src/Oblivion/Interface/Menus/SaveMenu.cpp:1109`):** Clicking `New Save` invokes `PrepForLoadSave:2532` -> `GenerateSaveGameFileName`.
- **T2 (`src/TESShared/TESSaveLoadGame.cpp:4850-4867`):** `iTry == 0` collides (`bFree = false`); `iTry = 1..99998` drops `acSuffix` from `acName`, repeating the identical `Exist(acPath)` check.
- **T3 (`src/TESShared/TESSaveLoadGame.cpp:4838`):** At `iTry >= 99999`, `sprintf(acSuffix, " #%d", iTry + 1)` overflows `char acSuffix[8]` on the stack and hangs/crashes.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Steps:** Create `quicksave.ess` in an empty `Saves\` folder, reload `quicksave.ess` and click `Save -> New Save` once to record the exact `Save 1 - ... .ess` name, overwrite that `Save 1 - ... .ess` file with a copy of `quicksave.ess`, relaunch `Oblivion64.exe`, load `quicksave.ess`, and click `Save -> New Save`.
- **Oracle:** Immediate main-thread hang / `0xC0000005` / `0xC0000409` stack-corruption crash inside `GenerateSaveGameFileName` with no `#2.ess` file created.

## Proposed Fix & Ripple Surface
- Append `%s` for `acSuffix` to the `acName` format string, widen `acSuffix` to `char[16]`, bound the retry count, and replace unbounded `sprintf`/`strcpy` on `acName`, `acPath`, and `apFileName` with bounded `snprintf` (matching open PR `#144`, paired with `PrepForLoadSave:2520` in sibling `PKT-au1a1a-02`).

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-04` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
