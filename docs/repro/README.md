# In-Engine Repro Scripts

A repro script is a block of console lines plus a few `@` directives. Copy it from a PR, open the console in `Oblivion64.exe`, and press `Ctrl+V`. It runs the same way on every machine, checks the result, and then puts the game back the way it was. You don't need the QA harness, Python, or any other tool.

- **Engine side:** upstream [`new-coke/viblivion#104`](https://github.com/new-coke/viblivion/pull/104) (fork branch [`gnarlyman/viblivion` `feat/console-repro`](https://github.com/gnarlyman/viblivion/tree/feat/console-repro), `src/Repro.h`, `src/Repro.cpp`; buildable anytime via `vibqa build --ref origin/main --pr 104`). It builds on console clipboard copy/paste + multi-line execution from [`new-coke/viblivion#102`](https://github.com/new-coke/viblivion/pull/102) (`cad3226`), which is **merged on `main`** so multi-line console commands can already be pasted directly in `Oblivion64.exe`. The format reference is the comment at the top of `src/Repro.h`.
- **Tracking:** [`H-187`](../issues/H-187/README.md).

## Using One

1. Load any save and stand in the world.
2. Copy the script, including its first line, `@repro <title>`.
3. Open the console (`` ` ``) and press `Ctrl+V`. The console closes and the script runs.
4. Watch it. It ends with a message such as `G-54 WarehouseLock moveto push-out: PASS (2 passed, 0 failed, 0 errors)`, shown on the HUD and in the console. The same lines are added to `Repro.log` beside `Oblivion64.exe`.

Other ways to start one: `repro <file>` runs a script file, `repro` runs the clipboard, and `repro stop` ends a running script (teardown still runs). Opening a menu or the console pauses the script along with the game.

**If you leave mid-run:**
- **Loading another save, or quitting to the main menu:** the script stops. It puts settings and toggles back but leaves the world you chose.
- **Quitting the game:** settings are put back before the game writes `Oblivion.ini`, so a script's values never reach your INI.

**What gets put back afterwards:**
- Held keys and the frame step.
- Game and INI settings changed with `SetGS` / `SetNumericINISetting` / etc., including `iMaxFPS` and the time multiplier. A script's change to `[HAVOK] bPhysicsInterpolation` takes effect at once (the game otherwise reads it only at startup), so a physics-mode bug needs no INI edit or restart.
- Debug toggles (`tgm`, `tai`, `tcl`, `tdetect`, ...) and the camera view.
- Last, the world itself, from a save the script makes before its first line. That save is deleted once the world is back; if the restore fails, it is kept and the console names it.

A `@keep` line skips the world restore. Purely visual toggles (`tfow`, `twf`, `tg`, `tt`, `ts`, `twr`) and `fov` are not tracked yet, so undo them on the script's last line.

## Running through the QA harness

Choose a build with #104 and a scenario that loads the world and leaves enough idle time for the script and its teardown. Avoid overlapping scenario input, especially console and menu events. Use the same virtual frame rate in the shim and the script.

- In the UI select **Shim 60Hz** and add `General:sHarnessConsole=0.5:repro E:\QA\road.txt` to INI overrides. Substitute the absolute path to your script on the worker machine.
- On the CLI add `--shim --ini 'General:sHarnessConsole=0.5:repro E:\QA\road.txt'` to `vibqa run-viblivion`. This starts the script half a second into the world. Use `--shim-fps 240` for an `@fps 240` test and allow enough scenario frames.
- The shim hides the SDL window by default while retaining GPU rendering and presentation. Confirm `headless_active` in the run summary. Set `VIBQA_HEADLESS=0` in the launching process for a visible run. A Windows desktop session is still required.
- Check the last verdict in `Repro.log` even when the job succeeds. The worker archives it and `Repro_*.png` as separate artifacts. Named captures have no paired Retail frame numbers. Use normal harness shots for Retail comparisons.

## Format

```text
@repro G-89 slow creep freezes at 240 FPS      <- first line: the title
; comment lines start with ; # or //
@fps 240                                       <- fixed 1/240 s game step (and frame cap)
@view third                                    <- camera in 3rd person
player.PositionWorld 6500 63424 1030 4.7124 Tamriel   <- any console line; waits for the load
SetGS fMoveCharWalkMin 1.5                     <- remembered and put back afterwards
@let x0 = player.GetPos X                      <- keep a value
@hold forward 3s                               <- hold a control (by its binding) for 3 s
@expect $x0 - player.GetPos X >= 4             <- check: ==, !=, <, <=, >, >=, optional +- tolerance
```

| Directive | Meaning |
|---|---|
| `@repro <title>` | First line. Names the run. |
| `@fps <N>` / `@fps off` | Fixed game step of 1/N s per frame, and the same frame cap (10–1000). |
| `@wait 1.5s` / `250ms` / `90f` / `load` | Waits for game time, frames, or a pending load. Under `@fps`, a time wait is a whole number of frames (`1s` at `@fps 60` is 60 frames). **When comparing frame rates, use time waits:** `30f` is 0.5 s at `@fps 60` but 0.125 s at `@fps 240`, so the two scripts act at different game times. That made a 0.2 u camera-height "difference" appear in G-106. |
| `@hold <input> <time>` | Holds a control for that long: `forward back left right attack activate block cast ready sneak run autorun automove jump pov grab`, or `key:<DIK>` / `mouse:<button>`. |
| `@press` / `@release <input>` / `@release all` / `@tap <input>` | Held until released / one frame. |
| `@view first` / `@view third` | Camera view. |
| `@expect <expr> <op> <number> [+- <tol>]` | A check; counts as PASS or FAIL. `<` and `>` take no tolerance. |
| `@let <name> = <expr>` | Keeps a value; later lines read it as `$name`. |
| `@ref <name> = <expr>` | Keeps the reference an expression returns, such as an object it places: `@ref box = player.PlaceAtMe 0001C6D1 1 75 0`. `$box` then reads as its form ID, in expressions (`$box.GetPos Z`) and console lines (`prid $box`). |
| `@print <expr>` / `@echo <text>` | Logs a value / text. |
| `@screenshot <name>` | Saves the next frame as `Repro_<name>.png` beside the game. |
| `@keep` | Leaves the world as the script left it (no restore). |

**Expressions** are ordinary script expressions (`player.GetPos X`, `GetAV Health * 2`, `GetNumericINISetting "fDefaultFOV:Display"`). An expression may name one reference by form ID (`00185fe1.GetPos X`). Without one, it runs on the reference selected with `prid`, else on the player.

**Runs repeat exactly.** Under `@fps`, every frame is exactly 1/N s of game time. At 240 FPS, physics steps on only some frames: one in four with interpolation on (1/60 s steps), one in two with it off (1/120 s steps). The runner lines the physics step up when the script starts, after each load and at each `@fps` change, so a line lands on the same physics frame every run however long the loads took. Combat AI is the exception: its timing still differs from run to run (see G-90 below).

**Errors are found before anything runs:** every malformed line is reported with its line number, and the script does not start. A console line is compiled when it runs, because a reference such as a door only exists once an earlier line has loaded its cell. A line that does not compile stops the script, and teardown still runs.

## Writing One for a PR

- **First line `@repro`, then the steps that show the bug,** at the frame rate that shows it (`@fps 240` for high-FPS bugs, `@fps 60` for everything else). Rely on teardown for cleanup; don't add undo steps.
- **Make the `@expect` lines the verdict:** they FAIL on the build with the bug and PASS on the fix. Take the expected value from Retail or 60 FPS, and choose a tolerance that covers the fixed build's spread but not the bug's.
- **Measure movement with `@let`** (`@expect $x0 - player.GetPos X >= 4`), not with an absolute end position, when the start point may vary.
- **Bugs that can only be seen** take a `@screenshot`, plus a comment that says what to look for.
- **Run it on the base and the fix before putting it in the PR.** With `@fps`, a run gives the same numbers every time.

## PR #92 Repros

All nine fixes in [`new-coke/viblivion#92`](https://github.com/new-coke/viblivion/pull/92) were run from the scripts in [`pr92/`](pr92/), on plain `Oblivion64.exe` with no shim:

- **Before:** `feat/console-repro` + `#88`.
- **After:** the same + `#92` `8adf67d`.

Each was run at least three times, with identical numbers every time. One base run at 240 FPS stalled on a loading screen that never closed. The script stopped itself after 60 s and tore down; that is [`G-105`](../issues/G-105/README.md), not part of `#92`.

| Script | Bug | Before (base) | After (`#92`) | Notes |
|---|---|---|---|---|
| [`1_g54.txt`](pr92/1_g54.txt) | G-54 WarehouseLock push-out (60 FPS) | **FAIL** `1522.7095, 2473.6257` | **PASS** `1523.7638, 2477.1221` | Exact Retail numbers from the PR. Same at 240 FPS. |
| [`2_g35.txt`](pr92/2_g35.txt) | G-35 swimmer stop depth (240 FPS) | **FAIL** `-58.94` | **PASS** `-64.54` | 60 FPS: `-64.90` on both. See note 1. |
| [`3_g68.txt`](pr92/3_g68.txt) | G-68 horse `moveto` height (60 FPS) | **FAIL** `530.37` | **PASS** `566.45` | Retail `567.3`. Needs a swim first; see note 2. |
| [`4_g93a.txt`](pr92/4_g93a.txt) | G-93a hover-ooze landing (240 FPS) | **FAIL** `1031.70` at 2 s (oozing ~0.86 u / 0.1 s) | **PASS** `1023.90` | 60 FPS: `1023.90` on both. |
| [`5_g93b.txt`](pr92/5_g93b.txt) | G-93b uphill slope drift (240 FPS) | **FAIL** `X 1942.72, Z 439.45` | **PASS** `X 1959.43, Z 426.94` | 60 FPS: `1961.90, 425.58` (-19 u / +14 u before). |
| [`6_g89.txt`](pr92/6_g89.txt) | G-89 slow creep freeze (240 FPS) | **FAIL** moved `0.0005` u | **PASS** moved `4.90` u | 60 FPS: `4.91` u. |
| [`7_g86.txt`](pr92/7_g86.txt) | G-86 long-range arrow drop (240 FPS) | arrow below the beam | arrow in the top of the beam | Screenshot check; pictures below. |
| [`8_g87.txt`](pr92/8_g87.txt) | G-87 water settle & swim drift (240 FPS) | **FAIL** `X 3496.66, Z -61.98` | **PASS** `X 3516.09, Z -75.01` | 60 FPS: `3518.39, -77.98`. |
| [`9_g88.txt`](pr92/9_g88.txt) | G-88 NPC push distance (240 FPS) | **FAIL** pushed `18.69` u | **PASS** pushed `27.38` u | 60 FPS: `24.71` u. |

| G-86 before (240 FPS) | G-86 after (240 FPS) |
|---|---|
| ![before](assets/g86_before_240.png) | ![after](assets/g86_after_240.png) |

Re-checked on 2026-12-11 on the final engine branch (`feat/console-repro` `d68b49a`, which lines physics up after loads) + `#88`, with and without `#92`: all nine results are identical to the table above, digit for digit.

**Notes, for the PR author:**

1. **G-35:** the PR's standalone steps (drop in at `coc ICTalosBridge03` and wait) leave the player floating at the surface. `GetPos Z` reads `-5.00` there on every build, so nothing shows. A short dive followed by letting go shows the 240 FPS stop error, and `#92` fixes it (`7.2` u off before, `1.6` u after). In this dive the swimmer stops *higher* than at 60 FPS. The PR describes it sinking about 7 u deeper. That figure comes from the longer `s_water_swim_horse` sequence.
2. **G-68:** the PR's standalone steps (`coc`, then `player.moveto 0004E28E -120 0 0`) give `529.6` on **both** builds, so they don't show the fix. The drop needs the swim that comes first in `s_water_horse_moveto_probe`. `3_g68.txt` includes it.
3. **G-93a / G-93b / G-87 / G-88:** the PR's numbers come from the harness timeline, so the absolute values differ a little from these scripts. The before/after split is the same.

## PR #99 Repros

[`new-coke/viblivion#99`](https://github.com/new-coke/viblivion/pull/99) (`1f824bb`) fixes four high-FPS physics bugs. The scripts in [`pr99/`](pr99/) were run on plain `Oblivion64.exe`, no shim:

- **Before:** `feat/console-repro` `d68b49a` + `#88`.
- **After:** the same + `#99`.

| Script | Bug | Before (base) | After (`#99`) | Notes |
|---|---|---|---|---|
| [`2_g92.txt`](pr99/2_g92.txt) | G-92 grab spring sag (240 FPS, `bPhysicsInterpolation=0`) | **FAIL** `67.72` | **PASS** `77.62` | Height of a grabbed cuirass above the player 0.1 s after the view levels. 60 FPS: `82.12`; 240 FPS with interpolation on: `81.05` on both builds. `#99` removes about 70% of the lag, not all of it. Same to 0.003 u over 3 runs each. |
| [`1_g90.txt`](pr99/1_g90.txt) | G-90 knockdown fling (240 FPS) | thrown out of view in **2 of 7** runs | dropped in place in **7 of 7** | Screenshot check, **not reliable**: the bug needs Aelwin in combat, and combat AI timing differs from run to run (seeding the game's random numbers did not change that). Without combat (`SetAlert 1`) or with AI off, no build shows it. His position after the fall does not separate the builds either. |

Not scripted: the wind fix in `bhkWindListener::Update`. The PR itself notes it could not be shown visually.

**Notes, for the PR author:**

1. **G-92:** in a script, `player.PlaceAtMe 0001C6D1 1 75 0` at Talos Bridge put the cuirass under the bridge deck and it fell into the river (every run); the script lifts it to `Z 1060` first. Raising the view by hand gives a different sag every try, so the script raises it in four fixed steps.
2. **G-92 at 60 FPS:** with interpolation off, 60 FPS gives `82.12` on both builds, as expected (the fix is inactive at 60 Hz).
