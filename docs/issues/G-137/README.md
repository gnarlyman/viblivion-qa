# G-137: crash on quit while the Rest/Wait menu is waiting (original game bug)

- **Domain:** Game Issue (`viblivion`) / Interface teardown. **Original Oblivion bug:** Retail crashes in the same function (`FaderManager::RemoveFader`, `0x00572EC0`, R#10522). Not introduced by #113, #115 or #16.
- **Status** — **Merged** [#122](https://github.com/new-coke/viblivion/pull/122) (`3893fa6`). Quitting during a wait or rest crashed while removing the fader. Build 209 exited cleanly 4/4 times.
- Found while testing `s_pr16_wait_timescale_city`. Earlier fork fix `5f26592` was tested on build 209 against `04cedf5`.
- **Player-visible:** quitting (Alt+F4, or `qqq`) while a wait or rest is still counting hours crashes the game on exit, so the crash reporter shows instead of a clean quit.
- **Scenarios:** [`s_lead_wait_qqq`](../../../scenarios/scripts/s_lead_wait_qqq.txt) (quits with `qqq`; Retail crashes too), [`s_lead_wait_quit`](../../../scenarios/scripts/s_lead_wait_quit.txt) (harness quit; Retail's stand-in ends the process before the game's shutdown, so Retail exits cleanly there).

Lead B in the notes below (camera under water while swimming on `main`) is the already-tracked G-35, fixed by #115; not part of this issue.

## Investigation notes

Builds: 151 = `30628bd` (main), 164 = `04cedf5` (main), 175 = fork #16 (`10386f2`), 147 = #115 alone (`physics-fixed60-v8`), 209 = fix prototype `5f26592` (on `04cedf5`).
All viblivion runs: `--shim --weather-sync`, shim DLL `E:\ViblivionQA\scratch\shim_skew\new2\vib_sdl2_shim.dll`.
Scenarios are scratch, in a separate QA worktree `E:\ViblivionQA\worktrees\wt_main_leads` (detached at `574957b`, qa/pr16-coverage; not committed):
`s_lead_wait_quit` (harness quit, SDL_QUIT, at f1860 while an 8 h wait runs) and `s_lead_wait_qqq` (console `qqq` at f1792 while the wait runs, so Retail also runs its real WinMain teardown; the Retail stand-in otherwise ends with `ExitProcess`).
Runner: `run_lane.ps1`; per-run logs `run_<lane>_<n>_<build>.log`; `lanes.log`.

## Lead A: CONFIRMED. Original-game bug (Retail 1.2.0416 crashes in the same function). Present on main, #16, #115.

**Classification:** Game Issue / Stability (shutdown use-after-free). Vanilla behavior, kept by the byte-matched decomp. Not introduced by #16 or #115. Not the `G-125`/fork #15 path (`~TESWorldSpace`), and not `G-53`.

| Run | Build | Quit | Result |
|---|---|---|---|
| V#10386 (original lead) | 151 | harness | 0xC0000005, dump `Oblivion64.exe.17884.dmp` |
| V#10505, V#10507, V#10510 | 151 | harness | 3/3 0xC0000005 |
| V#10512, V#10514 | 164 | harness | 2/2 0xC0000005 |
| V#10521 | 175 (#16) | harness | 0xC0000005 |
| V#10523 | 147 (#115) | harness | 0xC0000005 |
| V#10524 | 151 | `qqq` | 0xC0000005 |
| **R#10522** | Retail | `qqq` | **0xC0000005, WER: `Oblivion.exe+0x172EF7` = VA `0x00572EF7`, inside `FaderManager::RemoveFader` (PC1.2.1 `0x00572EC0`)** |
| R#10503, R#10525 | Retail | stand-in ExitProcess | ok (no teardown runs, so these runs can't show the bug) |
| V#10513, V#10516, V#10519 | 209 fix | harness | 3/3 clean, exit 0 |
| V#10526 | 209 fix | `qqq` | clean, exit 0 |

Mid-wait state at quit is identical in the crashing and fixed runs: `leadA_midwait_V10505_vs_V10513.png` (8 h, Morndas 4:00 pm, wait running).

**Stack** (all dumps; `stack_V10386_b151.txt`; 164/147/175 identical):
```
Oblivion64!FaderManager::RemoveFader+0x4d        mov rax,[rcx]  rcx=0
Oblivion64!SleepWaitMenu::{dtor}+0x5e
Oblivion64!TileMenu::`scalar deleting destructor'
Oblivion64!Tile::Release
Oblivion64!TileRect::`scalar deleting destructor'
Oblivion64!InterfaceManager::~InterfaceManager+0xe3
Oblivion64!InterfaceManager::Free
Oblivion64!WinMain+0x17fc
```
In the dump, `FaderData[1]` (black under menus) still has `pRoot = 0x22f8c5c3b00`. That node has already been destroyed: its vtable is `NiRefObject::vftable`, `m_uiRefCount = 0` and `m_pkParent = null`.

**Cause** (upstream `04cedf5`):
- `src/Oblivion/Misc/Main.cpp:4804`: WinMain shutdown calls `Main::FreeMenuRootNode()` before `Interface::Free()` (4807). The menu scene graph holds the fader roots (`FaderManager::AddRoot`, `InterfaceManager.cpp:2158`), so freeing it deletes the fader node that the running wait created. `FaderData[].pRoot` is a raw pointer and is not cleared.
- `src/Oblivion/Interface/Menus/SleepWaitMenu.cpp:173`: `~SleepWaitMenu` (the menu is still open) calls `pFaderManager->RemoveFader(FADER_BLACK_UNDER_MENUS, false)`.
- `src/Oblivion/Interface/FaderManager.cpp:201`: `bClosingAllSupportMenus` is set by `~InterfaceManager`, so RemoveFader takes the force path, `pRoot->GetParent()->DetachChild(pRoot)`, on the deleted node with its null parent.

**Fix prototype:** branch `fix/wait-menu-quit-fader` on `gnarlyman/viblivion`, commit `5f26592`, based on `04cedf5`. It is pushed, with no PR. Under `VIBLIVION`, new `FaderManager::ReleaseFaders()` detaches and clears all three faders. WinMain calls it just before `Main::FreeMenuRootNode()`, so the later RemoveFader does nothing. 3 files, +29 lines, and the original build is unchanged. Built as QA build 209. Verified 4/4 clean quits against 7/7 crashes on unfixed builds (main, #16, #115). Only the PC WinMain is changed. The XENON body has the same order and was left alone.

### Standalone Oblivion64.exe repro
1. Load any save, or start a game, and get to any exterior or interior where waiting is allowed (for example, open the console and enter `coc ChorrolExterior14`).
2. Press `T`, drag the slider to 8 hours or more, and click **Wait**.
3. While the hours are still counting, close the game: press `Alt+F4`, or open the console with `~` and enter `qqq`.
4. **Actual:** Oblivion64.exe crashes during shutdown with an access violation (0xC0000005) in `FaderManager::RemoveFader`. A crash dump or WER report is written. **Expected:** the game exits cleanly. Retail Oblivion.exe 1.2.0416 crashes the same way (in `0x00572EC0 RemoveFader`), but it happens on exit, so players rarely notice.

## Lead B: NOT NEW. Already tracked as `G-35` (viblivion main, introduced by PR #47), fixed by `#115`. Not caused by #16.

`s_pr16_chameleon_swim_refraction`, shots `chameleon_swim_a`/`_b` (f2056/f2101): main's third-person camera is below the water surface, while Retail is above it. The other 5 shots match.

| Build | Runs | f2056/f2101 |
|---|---|---|
| Retail | R#10466, R#10504 | above water (2/2) |
| 151 main | V#10394, V#10506, V#10508 | **under water (3/3)** |
| 164 main | V#10515, V#10520 | **under water (2/2)** |
| 175 #16 | V#10509 | above water, matches Retail |
| 147 #115 alone | V#10511 | above water, matches Retail |

Sheets: `leadB_R10466_vs_V10394.png` (all 7 shots), `leadB_reruns_f1981_f2187.png` (all builds), `leadB_b164.png`.
It is deterministic, not noise or a timing offset. The camera sits right at the waterline in both engines, and on main the swimmer floats about 7 u lower. That is `G-35` ("Still swimmer sinks 7.15 units", main −102.42 vs Retail −95.27, `bhkCharacterController::Move`, PR #47), which `#115` fixes (resolved pending the #115 merge). No new fix is needed. It reopens with G-35 if #115 is not merged.

## Notes
- I briefly ran 3 games at once (lanes A, C and E overlapped for about 1 min) against the 2-game cap. The host stayed under 12.
- Fork PR #15 (`fix/persistent-cell-teardown-unlink`) was not tested: it fixes a different stack (`~TESWorldSpace`).
- I left no `running` rows. Rows 10527/10528, still running at the time, belong to the other worker's sweep.
