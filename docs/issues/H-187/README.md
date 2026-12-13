# H-187: In-Engine Repro Scripts (Paste a PR's Reproduction Into the Console)

| Field | Value |
|---|---|
| **ID** | `H-187` |
| **Domain** | QA tooling, built into the game: the fork feature `gnarlyman/viblivion` `feat/console-repro` (not for upstream until the user decides) |
| **Category / Title** | In-Engine Repro Scripts (Paste a PR's Reproduction Into the Console) |
| **Status** | **WORKING on the fork — all 9 PR `#92` repros run; review fixes in; open items below** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary

Reproducing a PR by hand was a lot of work and needed the harness: timed key presses, `HoldKey`, waiting for loads, frame-rate settings, and cleaning up afterwards. A repro script is now pasted into the console and runs with no outside tools. It runs at a fixed frame step, checks its own result with `@expect`, and puts the game back the way it was. Usage, format, and the PR `#92` results are in [`docs/repro/README.md`](../../repro/README.md).

- **Engine:** `src/Repro.h` / `src/Repro.cpp`, plus hooks in:
  - `MenuConsole`: paste and the `repro` command.
  - `Main::OnIdle`: `Repro::Update()`, a single `bool` test when no script runs.
  - The quit path in `WinMain`: `Repro::Shutdown()`.
  - `TESSaveLoadGame::LoadGame` and the return to the main menu: `Repro::OnWorldReplaced()`.
  - The `FpsUnlock` harness dispatch: `Repro <file>`.
- **Commits on `feat/console-repro`:** `3b60611` to `4b30e5e`, on top of `#102` `5b69a72`.
- **Test builds:**
  - Before: `+#88` (`wt_repro_base`).
  - After: `+#88 +#92` (`wt_repro_after`).
  - Staged under `E:\ViblivionQA\repro\stage_{feature,base,after}`.

## Verified

- **PR `#92`:** all 9 fixes reproduce: 8 by `@expect` (FAIL before, PASS after), and G-86 by screenshot.
  - The same numbers came back on every run, more than 150 runs in total.
  - At 60 FPS, base and after give the same numbers, as they should for frame-rate bugs.
- **The real user flow:** a script copied to the clipboard, `` ` ``, then `Ctrl+V` (driven with real key presses) runs and closes the console.
  - The result is identical to running the same script from a file.
  - Blank lines before `@repro` are fine.
- **Teardown,** checked by a second script run right after the first:
  - The first script changes `tgm`, `tai`, a game setting, the FOV INI setting, `@fps 60`, then `iMaxFPS` 77 by `SetNumericINISetting`, the time multiplier, the view, and the cell.
  - The second script finds everything back: position, cell, FOV, `iMaxFPS` 0, time multiplier 1, view, and god mode.
- **`repro stop`** mid-run tears down on the next frame, and the second script finds everything back.
- **Loading another save mid-run** (`load weye` from the console): the script stops. Settings and toggles go back, the restore save is not loaded, and its file is deleted. A script's own `load` line keeps the script running.
- **Quitting mid-run** (`qqq`): `Oblivion.ini` keeps the original FOV, `iMaxFPS` and time multiplier, and the restore save is deleted.
  - The live INI save (`ApplyVideoSettings`) also waits while a script runs, so a crash mid-run cannot leave script values in the INI.
- **Validation:** a script with 10 different mistakes reports all 10 with line numbers and does not start.
- **Test scripts:** [`docs/repro/tests/`](../../repro/tests/).
  - `a.txt` then `b.txt`: teardown.
  - `long.txt` plus `repro stop`, `load weye` or `qqq` at 20 s, then `b.txt`.
  - `ownload.txt`: a script's own `load`.
  - `errors.txt`: validation.
  - `paste.txt`: paste with leading blank lines.

## Independent Review (17 Findings), Applied

**Fixed:**
- `repro stop` loaded a save from inside the console's key handler. It now only asks, and the next frame tears down.
- Quitting mid-run let the script's INI values be saved. `Repro::Shutdown()` now runs before the INI write.
- Loading another game or going to the main menu mid-run hung. It now stops without a restore.
- The restore save was deleted even when restoring failed. It is now kept, and the console says how to load it.
- `@fps` followed by `SetINI iMaxFPS` restored the wrong value. `iMaxFPS` and `fGlobalTimeMultiplier` now go through the settings journal.
- Release used the input's current binding. Each input now remembers the key it pressed.
- `@hold` after `@press` let go of the press.
- Under `@fps`, time waits now count frames, because adding up 1/N s in floats can run a frame long. `@wait 0` no longer waits.
- Load timeouts now leave out time with the console open, and the start wait has a timeout.
- Parsing: `inf`/`nan` are refused, `@ fps` with a space works, `$` that is not a value name is left alone, and a tolerance on `<`/`>` is refused.
- Clipboard line numbers now count blank lines.

**Not changed:**
- **"`Evaluate` ignores `Script::Run`'s result":** a false positive. `Run` returns false for a block that runs to its end, so checking it broke every expression.
- **"Use `SetVisible(0)`":** the console stays closed through `ToggleVisible`, the way the game's own commands close it.
- **Cosmetic toggles** (`tfow`, wireframe, sky, grass and water toggles, `fov`) are not restored. They need getters; see the open items.

## Open Items (for when the user is back)

1. **Stuck loading screen after `PositionWorld` at 240 FPS:** 4 of about 130 runs, with 8 to 12 games at once. This is now [`G-105`](../G-105/README.md), a game-side candidate. The runner handles it: it stops after 60 s, names menu `1007`, saves `Repro_stopped.png`, and tears down.
2. **G-35 standalone steps:** at the surface `GetPos Z` reads `-5.00` on every build. The script dives instead, and there the error is in the opposite direction from the PR text (see the notes in `docs/repro/README.md`).
3. **G-68 standalone steps in PR `#92` don't reproduce** (`529.6` on both builds). The drop needs a swim first; `3_g68.txt` includes it.
4. **G-86 has no numeric check.** A script expression cannot get the fired arrow's position, so the check is a screenshot. `@ref` (added for PR `#99`) holds a reference a line returns, but firing an arrow returns none.
5. **Screenshots are large:** the RHI writes uncompressed PNGs (about 6 MB at 1904×1041).
6. **Cosmetic toggles are not torn down:** `tfow`, `twf`, `ts`, `tg`, `tt`, `twr`, and `fov`. Each needs a getter before it can join the toggle table. Until then, a script that uses one should undo it on its own last line.
7. **Expected values don't hold on Mac (2026-12-11, user report):** G-54 from the same `weye.ess` lands at `1511.47, 2500.42` on Mac (first run, other save: `1510.90, 2498.45`), about 25 u from both Windows values (`1522.71, 2473.63` without #92, `1523.76, 2477.12` with). Repeatable on Mac: two runs from `weye` gave bit-identical `1511.4702, 2500.4202` (10:02 and 10:05). G-68 on the same Mac build (with #92), halfway-point check `> 548`: PASS at `566.4479`, within 0.003 u of Windows (`566.45`), so the platform gap is not general; it is large in G-54's wall push-out. G-86 on the same Mac build: the arrow sticks in the top of the upper beam at the same spot as Windows with #92 (`runs\after_7_g86`); without #92 it hangs below the beam (`runs\base_7_g86`). (That run's `@echo Z = player.GetPos Z` printed literally: `@echo` fills in `$variables` only.) A third run with the Windows run's exact `Oblivion.ini`, `Plugins.txt` and `DLCList.txt` gave the same bits, so settings and load order are ruled out. Whether #92 changes the Mac result is not yet known. Suspects (unproven): clang on arm64 fuses `a*b+c` into FMA by default (`-ffp-contract=on`; the macOS build sets no `-ffp-contract=off`), while MSVC x64 `/fp:precise` doesn't; the aarch64 build's SSE→NEON layer (`src/Port/Posix/include-aarch64`, `SSE2NEON_PRECISE_SQRT/DIV` make `rsqrt`/`rcp` exact where x86 uses 12-bit approximations, used in `hkSseVector4.inl`), or Havok code that is x86 asm on Windows (`hkGsk.asm`) and a C path elsewhere. If so, absolute Retail coordinates can only be checked on x64, and the scripts need a platform-neutral check.
8. **Upstreaming:** not proposed upstream. That is the user's call, and Gemini or the user own `new-coke/viblivion` PRs. The user asked for PR `#99`'s description to carry its scripts (2026-12-11); done.
9. **G-90 (PR `#99`) can't be reproduced reliably:** the fling needs Aelwin in combat, and combat AI timing differs between runs even under `@fps` with the physics phase lined up. Seeding the game's RNG (`Random(seed)` at script start) did not help, so it was taken out again. Without combat (`SetAlert 1`) or with AI off, no build flings. Base flung in 2 of 7 runs, `#99` in 0 of 7. `1_g90.txt` is a screenshot script that says so. A numeric check would need the ragdoll's position: `GetPos` does not follow a ragdoll.

**Added 2026-12-11 for PR `#99`** (fork `feat/console-repro`, on top of the user's squashed `e46e868`):
- `2693199` `@ref <name> = <expr>`: keeps a reference an expression returns (`player.PlaceAtMe`); `$name` reads back as its form ID in expressions and console lines. A script's `SetNumericINISetting "bPhysicsInterpolation:HAVOK"` now takes effect at once and is put back at teardown.
- `d68b49a` the physics step remainder is reset at script start, after each load and at `@fps` changes, so lines land on the same physics phase every run. G-92's check went from a 1.4 u spread over 3 runs to 0.005 u. The nine PR `#92` scripts give identical numbers with it.
