# S-78: `TESFile` & `TESDataHandler` Unbounded `sprintf` / `lstrcatA` Stack Overflows on `char[0x104]` Buffers

| Field | Value |
|---|---|
| **ID** | `S-78` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71, #147, #148)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESFile` and `TESDataHandler` format plugin filenames and arbitrary `.esp` asset strings into fixed `char[0x104]` (`260`-byte) stack buffers using unbounded `sprintf`, `lstrcpyA`, and `lstrcatA`:
1. `TESFile::IsFileVersionTooHigh` (`TESFile.cpp:362-363`): 50-byte format literal + `m_Filename` overflows `ptempstr[260]` for valid NTFS filenames `>= 211` chars.
2. `TESDataHandler::ConstructObjectList` (`TESDataHandler.cpp:621,712`): dead `sprintf(message, "Loading Files %d%% (%s)", ...)` overflows unused `message[260]` for filenames `>= 239` chars.
3. `TESDataHandler::CheckModels` (`:3716-3746`) & `CheckIcons` (`:4216,4242,4261`) (console `tac 1`): formats arbitrary `.esp` `MODL`/`ICON`/`EDID` strings (and copies `afile[0x200]` into `fname[0x104]`) into 260-byte stack buffers.
4. `TESFile::OpenTES` (`:1110-1129`, plus overlapping self-copy from `:1274`), `CloseTES` (`:700-725`), `MastersChanged` (`:521`), and `BuildFileList` (`:1009-1010`) use unchecked `lstrcpyA`/`lstrcatA`/`sprintf` into `char[260]`.

## Chronological Witness (`T0..Tk`)
- **T0 (`Main.cpp:3259`):** Enable `Data\<215 'a's>.esp` (`fVersion = 2.0f`) in `Plugins.txt` and launch `Oblivion64.exe`.
- **T1 (`src/TESShared/TESFile.cpp:363`):** `IsFileVersionTooHigh()` writes 269 bytes into `ptempstr[260]` -> `0xC0000409` `/GS` stack smash.
- **T2 (`src/TESShared/TES.cpp:4328 -> TESDataHandler.cpp:3718`):** With a 280-char `MODL` record in `Data\long_modl.esp`, console `tac 1` overflows `fname[260]` -> `0xC0000409`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run Variant A (`219`-char `fVersion = 2.0f` `.esp` at startup) and Variant B (`280`-char `MODL` `.esp` + console `tac 1`), confirming `0xC0000409` `/GS` crashes.

## Proposed Fix & Ripple Surface
- Replace unbounded `sprintf`/`lstrcpyA`/`lstrcatA` across `TESFile.cpp` and `TESDataHandler.cpp` with `snprintf` (`_TRUNCATE`), remove the unused `message` buffer in `ConstructObjectList:712`, and guard `OpenTES` against overlapping `m_Path`/`m_Filename` self-copies.

- **Audit Unit / Packet:** `AU-1A-2` / `PKT-au1a2-05` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
