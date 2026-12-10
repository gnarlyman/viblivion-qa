# ~~GH-#8 (`P2`): Uncapped MainMenu at `iPresentInterval=0` Lockup & `--shim-fps` Spin~~

| Field | Value |
|---|---|
| **ID** | `GH-#8` |
| **Domain** | Game Issue |
| **Category / Title** | Modernization / MainMenu Uncapped `iPresentInterval=0` Lockup |
| **Status** | ~~**MERGED ON `main` (PR #55 (`fb4ba82`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Capped `MainMenu` (and Options/Load submenus via `Tile::GetMenuByClass(eMainMenu)`) at `120 FPS` under `iPresentInterval=0, iMaxFPS=0` while leaving world uncapped: `4,593.5 -> 120.0 FPS` (`8.333 ms`) MainMenu, `412.4 FPS` In-World on unshimmed `Oblivion64.exe`

## Evidence & References

[PR #55](https://github.com/new-coke/viblivion/pull/55) (`54bedac`) / [pr_main_menu_fps_cap.png](<artifacts_root>/artifacts/solid_5_issues/gh8/pr_main_menu_fps_cap.png)

## Detailed Notes (Section B3 — Upstream GitHub Issues Triage & Resolution (`#8`, `#30`, `#32`, `#36`, `#37`, `#38` + Non-Bugs `#7`, `#17`, `#29`, `#31`, `#39`))

- **GH-#8 (`P2`): Uncapped MainMenu at `iPresentInterval=0` Lockup & `--shim-fps` Spin** — **OPEN UPSTREAM — [PR #55](https://github.com/new-coke/viblivion/pull/55) (`fix/main-menu-fps-cap`, `Fixes #8`, `54bedac`)** — *Game Issue (Modernization `TES4_FPS_UNLOCK`)*. Capped MainMenu (and Options/Load submenus via `Tile::GetMenuByClass(eMainMenu)`) at `120 FPS` when `iPresentInterval=0` and `iMaxFPS=0` while leaving gameplay uncapped (`4,593.5 -> 120.0 FPS` median on MainMenu, `412.4 FPS` In-World on unshimmed `Oblivion64.exe`); previously fixed `LimitFrame()` virtual-clock spin on `b27`/`b28`. **Standalone Repro on `main` (`de4912a`):** Set `iPresentInterval=0`, `iMaxFPS=0`, `bShowFPS=1` in `Oblivion.ini`, launch `Oblivion64.exe` -> main menu spins uncapped at thousands of FPS.
