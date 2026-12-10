# I-06: Controls — Strafe Bindings Saved as `003F3F3F` (Strafing Stops Working)

| Field | Value |
|---|---|
| **ID** | `I-06` |
| **Domain** | Needs Triage |
| **Category / Title** | Controls — Strafe Bindings Saved as `003F3F3F` (Strafing Stops Working) |
| **Status** | **OPEN — cause unknown, user-reported recurring** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found during interactive play of build `37` (`E:\ViblivionQA\play`, real profile INI, played over a Sunshine stream). The game reads and writes bindings under `SlideLeft`/`SlideRight` (`userActionKeys`, `src/Oblivion/Misc/controls.cpp:1369`); the user's `Oblivion.ini` had `SlideLeft=003F3F3F` and `SlideRight=003F3F3F` (keyboard, mouse and joystick all `0x3F`), so A/D did nothing. Every other binding was default; the user's `Oblivion.ini.bak_before_drive` (2026-11-12) had the defaults, so the values changed since then. Nothing in the game's control code writes `0x3F` to these actions (only `QuickSave` defaults to `0x3F`, F5), and the harness never writes the profile INI (sandboxes use `bUseMyGamesDirectory=0`). Restored to `001EFFFF`/`0020FFFF` with the user's consent (backup `Oblivion.ini.bak_strafe_20261207-204404`); three in-game settings saves (HDR off/on) kept them. Next: if it recurs, compare the INI before/after the session and note what was done in game (Controls menu, controller connected through the stream).

## Evidence & References

user report 2026-12-07; INI lines `294`/`295`
