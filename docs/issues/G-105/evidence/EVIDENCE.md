# G-105 evidence: loading screen stuck when a load starts in the post-load black frames (fork PR #28)

- **PR:** [`gnarlyman/viblivion#28`](https://github.com/gnarlyman/viblivion/pull/28), fix `8bb16a0` (build 226), base upstream `main` `04cedf5` (build 164).
- **Domain:** Game Issue (`viblivion`), UI / Menu (loading screen). Original-game bug: Retail `0x0040D522`–`0x0040D5E7` has the same logic.
- **What the fix does:** in `Main::Swap` (`Main.cpp` ~3358), under `#ifdef VIBLIVION`, if the loading menu is open after fade frame 1, the fade count restarts, so the new load gets its own frame 1 (which closes its loading menu) and its own 10 black frames.

## `@repro` script

[`../repro/g105_fast60.txt`](../repro/g105_fast60.txt) (same as [`../g105_fast60.txt`](../g105_fast60.txt)): `@fps 60`, `tgm`, then 20 `player.PositionWorld` teleports between four exterior spots with no wait between them, and `@expect MenuMode == 0`.

- **How it is started:** through `s_repro_idle_long` with `--shim --shim-fps 60 --ini "General:sHarnessConsole=0:repro <script>"` (start delay **0**, not the usual 0.5). Delay 0 starts the script during the save load's black frames, so the first teleport begins in fade frames 2–10 of that load. This is a deliberate exception to the 0.5 s rule: with 0.5 s the script starts after the window has closed and nothing happens (0/7 runs in the PR work; the PR's diagnostic build V#10961 logged the sequence).
- **Verdict:** on the bug the first teleport's loading menu (1007) never closes; the runner stops after 60 s with `a load did not finish within 60 s (menu 1007 is open)` and the result `STOPPED`, and saves `Repro_stopped.png`. With the fix all 20 teleports finish and `MenuMode == 0` passes.

| Build | Run | Verdict |
|---|---|---|
| `main` 164 | V#11707 | **STOPPED** at teleport 1 (menu 1007 open) |
| `main` 164 | V#11714 | **STOPPED** at teleport 1 (menu 1007 open) |
| `main` 164 | V#11725 | **STOPPED** at teleport 1 (menu 1007 open) |
| fix 226 | V#11708 | **PASS** (20 teleports, `MenuMode = 0`) |
| fix 226 | V#11715 | **PASS** |
| fix 226 | V#11724 | **PASS** |

Earlier runs from the PR work, same idea with other scripts: `main` stuck 6/6 (V#10960, V#10968, V#10969, V#10970, V#10980, V#10981), fix 0/16.

Stuck screen on `main` (V#11707, `Repro_stopped.png`): the loading screen with a full bar, 60 s after the teleport.

![main 164 stuck](base164_V11707_repro_stopped.png)

### Tried and not used

- `g105_reload.txt` (scratch): `load` a save made in a small interior, then `PositionWorld` on the next line. Both builds passed (V#11703 main, V#11702 fix): `load` waits until the world is ready (no queued references), which takes longer than the 10 black frames.
- A scenario that re-ran the teleport from the console history (console, Up, Up, Enter every 8 frames) did not teleport at all (V#11739 main, V#11741 fix: identical menu-mode traces); the console's Up key did not bring back the command in the harness.

## Scenario versus Retail

[`s_g105_loading_reopen`](../../../../scenarios/scripts/s_g105_loading_reopen.txt): three back-to-back console `player.PositionWorld` teleports between two exteriors (B, A, B), a shot after each.

The bug needs the second load to start within 10 frames (167 ms) of the previous one finishing. Typed console input takes 2 frames a character and the console closes on each load, so a scenario cannot reach that window on either engine. The scenario is therefore a no-change check: normal back-to-back teleports must load and close the same way on Retail, `main` and the fix.

The scenario uses `coc Wilderness02`, `coc OldBridgeExterior`, `coc Wilderness02` (as in `s_cell_tour`). A first version teleported with `player.PositionWorld` to a mountain top; Retail hung while loading it (R#11909, no frames after frame 1194, killed and marked failed), so it was replaced.

Sweeps with `--shim --weather-sync --parallel-viblivion 1 --parallel-retail 1`, Retail golden R#11966:

| Build | Run | Result vs Retail | Headline | Visual | State |
|---|---|---|---|---|---|
| `main` 164 | V#11971 | PARTIAL_MATCH | 86.55% | 73.18% | 99.89% |
| fix 226 | V#11979 | PARTIAL_MATCH | 86.55% | 73.18% | 99.89% |

- All three loads close on Retail, `main` and the fix; every shot is in the right cell, in the world, with the HUD.
- The visual score is held down by grass, which is drawn differently from Retail in these exteriors (same on both builds); the scenery, position and view match.
- The fix's four shots are pixel-identical to `main` (0.000% of pixels differ by more than 8 levels).
- Reports: `E:\ViblivionQA\scratch\evid4\sweep_b164_g105.json`, `sweep_b226.json` (local).

| Retail R#11966, frame 2288 (after the third load) | `main` 164 V#11971 | fix 226 V#11979 |
|---|---|---|
| ![](scn_retail_R11966_f2288.png) | ![](scn_main164_V11971_f2288.png) | ![](scn_fix226_V11979_f2288.png) |

## Confidence: **Medium**

- **Meets High on:** base fails 3/3 and the fix passes 3/3 on the same script; the verdict is objective (`STOPPED` on a menu that stays open vs `@expect MenuMode == 0`); the root cause is proven by the diagnostic log V#10961 (fade frame 1 at frame 425, `PositionWorld` at fade frame 5 opens menu 1007, `CreateFader` returns early, the fader is removed with the menu open).
- **Why not High:** the bug case was not run on Retail (it cannot be staged with typed input), and the fix intentionally differs from Retail, which has the same bug (disassembly only). The scenario only shows that normal loads still match Retail.
- The `@repro` start uses delay 0 instead of the standard 0.5 s (needed to land in the window).

## Remaining doubts

- Not reproduced by hand in `Oblivion64.exe` without the harness (V#10989, V#10991 in the PR work did not trigger it). In play it needs a mod or script that teleports right after a load.
- Not shown on Retail directly.

## Standalone `Oblivion64.exe` steps

The window is 10 frames after a load, too short to hit by typing. A script started by the game during a save load's black frames hits it every time:
1. Copy [`g105_fast60.txt`](../repro/g105_fast60.txt) next to `Oblivion64.exe`.
2. In `Oblivion.ini`, under `[General]`, set `sHarnessConsole=0:repro g105_fast60.txt` (runs the console line `repro g105_fast60.txt` as soon as the world appears after a load). Remove it afterwards.
3. Start the game and load any exterior save.
4. **Before:** the first teleport's loading screen stays up with a full bar; after 60 s the console reports `a load did not finish within 60 s (menu 1007 is open)` and the game stays on the loading screen. **After:** all 20 teleports finish and the script reports `PASS`.

Step 2 uses the game's built-in start-up console hook; it was verified only through the harness (the `--shim` runs above), not in a by-hand session.
