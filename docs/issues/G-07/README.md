# ~~G-07 (`P2` / Issue #28): `Alt+F4` Executes a Post-Quit `OnIdle()` Frame Flashing 3D Player Character Without Menu Background~~

| Field | Value |
|---|---|
| **ID** | `G-07` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | Port / SDL2 Event Loop & Quit Timing (`TES4_SDL`, Issue #28) |
| **Status** | **MERGED ON `main` (PR `#33`, `f3128e1`, `2026-12-06T10:29:07Z`)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`Alt+F4` delivered `SDL_KEYDOWN(F4)` + `SDL_QUIT` in one `PumpEvents()`, yet `WinMain` called `OnIdle()` before checking `bQuitGame` -> fixed by checking `bQuitGame` immediately after `PumpEvents()` (`post_quit_presents=0` on `b14`)

## Evidence & References

[PR #33](https://github.com/new-coke/viblivion/pull/33) (`f3128e1`) / [Issue #28](https://github.com/new-coke/viblivion/issues/28) / [V#470 vib_f00900.png](<artifacts_root>/artifacts/vib_run_470/vib_f00900.png), [V#473 vib_f00850.png](<artifacts_root>/artifacts/vib_run_473/vib_f00850.png)

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**G-07 (`P2` / Issue #28): `Alt+F4` Executes a Post-Quit `OnIdle()` Frame Flashing 3D Player Character Without Menu Background**~~ — **MERGED ON `origin/main` (`f3128e1`, Merged [PR #33](https://github.com/new-coke/viblivion/pull/33), `2026-12-06T10:29:07Z`, closes [Issue #28](https://github.com/new-coke/viblivion/issues/28))** — *Game Issue (Port / SDL2 Event Loop & Quit Timing `TES4_SDL`)*. `port::PumpEvents()` ([PlatformSDL.cpp:350-373](https://github.com/new-coke/viblivion/blob/main/src/Port/SDL/PlatformSDL.cpp#L350-L373)) drained both `SDL_KEYDOWN(SDL_SCANCODE_F4)` (`DIK 0x3E` latched in [InputSDL.cpp:104-114](https://github.com/new-coke/viblivion/blob/main/src/Port/SDL/InputSDL.cpp#L104-L114)) and `SDL_QUIT` (`bQuitGame = 1` at [Main.cpp:4238-4242](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Misc/Main.cpp#L4238-L4242)) before `WinMain` checked `bQuitGame` after `OnIdle()` (unlike vanilla `WinProc`/`WinMain` at [cluster_004060f0.cpp:80-191](<local_artifact>) and [cluster_0040df80.cpp:771-806](<local_artifact>)), rendering `pPlayer3D` over unblurred world (`33.87%` vis pre-fix in `R#468`/`V#470`: [retail_f00900.png](<artifacts_root>/golden/s_alt_f4_quit_flash/run_468/retail_f00900.png) vs [vib_f00900.png](<artifacts_root>/artifacts/vib_run_470/vib_f00900.png), [diff_f00900.png](<artifacts_root>/artifacts/cmp_468_470/diff_f00900.png), [V#470 shim.log](<artifacts_root>/artifacts/vib_run_470/shim.log) `post_quit_presents=1`, [V#470 RHI.log](<artifacts_root>/artifacts/vib_run_470/RHI.log)). Fixed in [Main.cpp:4721-4722](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Misc/Main.cpp#L4721-L4722) (`if (appMain->bQuitGame) break;` after `port::PumpEvents()`) and verified on `b14` (`R#471` vs `V#473`: `post_quit_presents=0`, `48` pipelines, `97.88%` head / `95.77%` vis, [V#473 vib_f00850.png](<artifacts_root>/artifacts/vib_run_473/vib_f00850.png), [V#473 shim.log](<artifacts_root>/artifacts/vib_run_473/shim.log); async RHI `V#474`: `post_quit_presents=0`; canaries `s_walk` `R#475`/`V#476` `97.86%` head and `s_menus_tabs` `R#477`/`V#478` `99.79%` head).
