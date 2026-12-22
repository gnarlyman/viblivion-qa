# S-66: Save Preview Pipeline Overflows (`ReadSaveGameData` Square `NiPixelData`, `TakeSaveGameScreenShot` Portrait Overread & `LoadMenu`/`SaveMenu` `TempString[0x12C]` Stack Smash)

| Field | Value |
|---|---|
| **ID** | `S-66` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-004` (`BUFFER_ARITHMETIC`, `SAVELOAD_SYMMETRY`, `RENDER_RESOURCE`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Three coupled buffer/null defects exist across `.ess` header screenshot generation, header deserialization, and Load/Save menu preview formatting:
1. **`ReadSaveGameData` (`src/TESShared/TESSaveLoadGame.cpp:6122-6201`, covered in open PR `#144`):** Allocates square `new NiPixelData(iwidth, iwidth, ...)` (`6193`) instead of `(iwidth, iheight, ...)` and copies unchecked `iheight * iwidth * 3` bytes into it (`6195`), lacks `aiSize` remaining-byte checks and string NUL-termination / `clength == 0` initialization of `apPlayerName`, and dereferences `NiSourceTexture::Create()` (`6200-6201`) without a null check (`NiSourceTexture.cpp:407`).
2. **`TakeSaveGameScreenShot` (`src/Oblivion/Misc/Main.cpp:3989-4041`, STILL PRESENT beyond PR `#144`):** Creates a `256x256` offscreen surface (`kRect.pBits`), computes `uiWidth = 256 * (ScreenHeight / ScreenWidth)` (actual screenshot height), and on portrait windows (`ScreenHeight > ScreenWidth`) reads past `256x256x4` bytes of `kRect.pBits` (`4039`) while writing `iheight > iwidth` into `.ess`.
3. **`LoadgameMenu::UpdatePictureText` (`LoadMenu.cpp:106-145`) & `SaveMenu::UpdatePictureText` (`SaveMenu.cpp:800-826`, STILL PRESENT beyond PR `#144`):** Formats five strings (`pPlayername`, `pLocationname` — up to `254` chars each — plus `pLevel`, `pDay`, `pFileDate`) via unbounded `sprintf` into `char TempString[0x12C]` (`300` bytes), smashing the stack by up to `~256` bytes.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/Misc/Main.cpp:4005-4039`):** Saving in a `720x1280` portrait window overreads `256x256` `kRect.pBits` by `203,776` B and writes `iwidth=256, iheight=455` to `.ess`.
- **T1 (`src/TESShared/TESSaveLoadGame.cpp:6193-6195`):** Highlighting the save in Load/Save menu allocates `NiPixelData(256, 256)` (`196,608` B) and copies `349,440` B (`152,832`-B heap write overflow).
- **T2 (`src/Oblivion/Interface/Menus/LoadMenu.cpp:145`, `SaveMenu.cpp:826`):** Highlighting any save whose valid player + location names exceed ~260 combined chars writes `> 300` B into `char TempString[300]`, corrupting the stack cookie (`0xC0000409`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Portrait Repro:** Run `Oblivion64.exe --guard-heap 1` in windowed `720x1280`, run `save portrait_repro`, and open Load Game menu -> immediate `0xC0000005` heap/surface AV.
- **Stack Overflow Repro:** Place a `.ess` with valid NUL-terminated 180-char player and location names in `Saves\`, open Load or Save menu, and select it -> deterministic `0xC0000409` `/GS` stack-overrun crash.

## Proposed Fix & Ripple Surface
- Land PR `#144`'s `ReadSaveGameData` bounds/NUL/null-texture fixes (using `(iwidth, iheight)` dimensions), clamp/scale portrait dimensions in `TakeSaveGameScreenShot` (`Main.cpp:4005-4039`) so both dimensions stay `<= 256` (within the offscreen surface pitch/height), zero-init `pPlayername`/`pLocationname`, and widen `TempString` + use `snprintf(TempString, sizeof(TempString), ...)` in both `LoadMenu.cpp:145` and `SaveMenu.cpp:826`.

- **Audit Unit / Packet:** `AU-1A-1` / `PKT-au1a1b-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
