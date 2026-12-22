# S-51: `Main::DisplayDebugText` Stack Buffer Overflows (`char acText[200]`) and Unchecked `iDebugTextFont` Array Index

- **Domain:** Game Issue -> Stack Buffer Overflow & OOB Read (`PB-004`)
- **Severity:** HIGH
- **Location:** `src/Oblivion/Misc/Main.cpp:1733-1736, 1765, 2019, 2106, 2128-2150`

## Root Cause
1. `Main::DisplayDebugText()` indexes `FontManager::Instance()->pFont[iDebugTextFont.uValue.i - 1]` and dereferences `pFont->GetBaseLine()` without clamping `iFontIndex` to `[0, 4]` or checking `pFont != NULL`.
2. `DisplayDebugText()` formats unbounded cell, actor, horse, sequence, and file names into `char acText[200]` via `sprintf` and `strcat` (`Main.cpp:2019, 2106, 2128-2150`), whereas `SetCellFullName`, `SetActorFullName`, OBSE `SetName`, and `.esp` `FULL` records permit 511+ byte names.

## Proposed Fix
Clamp `iFontIndex` to `[0, 4]` (returning early if `!pFont`), null-check `GetHorse()->GetCurrentAIProcess()`, enlarge `acText` (e.g. `char acText[1024]`), and replace all `sprintf`/`strcat` writes into `acText` with `snprintf`.

- **Audit Unit / Packet:** `AU-0-3-2` / `PKT-au032-05` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
- **PR Relation:** `NONE`
- **Status:** **PROMOTED -> [`G-174`](../G-174/README.md)** (confirmed `0xC0000409` `/GS` stack smash in `vib_run_13841`, Build `#355`, `--guard-heap 0`, `SetCellFullName` 220 `'A'`s + `sdt 0` + `tdt`)
