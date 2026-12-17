# G-135 fix notes (2026-12-16)

## Fix
- #17 `fix/cell-apptime-float32-precision`: `3b8fd81` -> `020fa69` (fast-forward).
- #19 `test/pr16-plus-pr17`: `c4d8085` -> `b30ebdb` (020fa69 cherry-picked onto c4d8085, same way c4d8085 was built).
- Control (local only, not pushed): `4c806c1` = 020fa69 without the time-base shift call.
- Change: removed #17's `ClearAllCells(false,false)` + player detach in `TESSaveLoadGame::LoadGlobalData` (kept `m_bLoadingFromMainMenu -> fCellAppTime = 0`).
  In `TES::LoadGame`, when a saved clock >= 16,384 s is rebased and the pre-load clock was >= 16,448 s, the app-time bases of every
  NiTimeController (m_fStartTime/m_fLastTime) and active NiControllerSequence (m_fOffset; m_fStartTime/m_fEndTime while easing/transitioning)
  under the ACTIVE quad nodes of the loaded interior / grid cells and the temp node manager are moved by (rebased - saved), an exact multiple
  of 4096 s less 64 s. Loaded animations then see the same time step as with the saved clock (Retail).

## Builds
- 190 = main+#17+fix `020fa69` (label g135fix-main-020fa69)
- 192 = #16+#17+fix `b30ebdb` (g135fix-pr16-b30ebdb)
- 193 = control, no shift `4c806c1` (g135ctl-noshift-4c806c1)
- Baselines: 175 (#16), 179 (main+#17 old), 180 (#16+#17 old), Retail tagged 181.

## Scenarios
- On main f81d02c: s_door_abomb_rebase_qs, s_door_abomb_rebase, s_door_abomb_freeze.
- New, local only in E:\ViblivionQA\worktrees\qa_g135 (not committed): s_door_abomb_rebase_low_qs (fAnimationMult 10000, clock ~11,700 s),
  s_door_abomb_rebase_xcell2 (console save, coc RoxeyInn, reopen console, console load back into the 2nd floor). s_door_abomb_rebase_xcell (v1) is
  invalid: coc closes the console so its `load` was never typed (R#10123, V#10125).

## Results (MAD = mean abs grey diff vs Retail, 0-255, 320x240)
- qs (F5/F9): 190 V#10109/V#10110, 192 V#10137/V#10138 vs R#10057/R#10062. No loading screen, fade through black like Retail, no
  "You can't Quickload" message. Post-load MAD <= 4.3 (190) / <= 6.0 (192); 175 <= 6.1; old 180 up to 53.8. Door fully open by 2021, closed at 2520.
  fCellAppTime after load 1,311.35 (190) / 1,278.00 (192): rebased.
- console load: 190 V#10111/V#10112, 192 V#10139 vs R#10042/R#10044. Console stays open after load, door held, close command typed into the
  game and casts the spell exactly as Retail (2380-2520 MAD 1.4 on 190; 192 8.9 = spell effect phase; 175 18.3). After-load clock 1,304 / 1,271.
- low clock (<16,384 s): R#10124, 190 V#10126, 192 V#10156. Fade, no rebase (11,714 / 11,710 vs Retail 11,713), MAD <= 6.1.
- cross cell (xcell2): R#10141/R#10211 (identical), 175 V#10212, 190 V#10145/V#10186/V#10209, 192 V#10147/V#10210. Console stays open after the
  load, door continues from the saved angle and opens/closes like Retail, clock rebased (1,309-1,311 / 1,276-1,277). Black fade on load is
  present in some Viblivion runs and skipped in others (V#10186, V#10209, V#10210 and baseline 175 V#10212 cut straight to the cell); Retail
  fades both times. Same on #16 without #17, so not caused by #17/G-135 (shim timing?); not investigated further.
- s_door_abomb_freeze: 190 V#10151, 192 V#10166 vs old 180 V#10014: MAD <= 0.6 every shot (door swings; Retail R#10012 frozen as expected).
- 600k @repro: 60 FPS PASS 6/0/0 on 190 V#10153 and 192 V#10165; 240 FPS PASS 6/0/0 on 190 V#10152 and 192 V#10185 (status timeout = idle to quit timer).
- control 193 V#10146 (qs) vs 190: MAD <= 0.9 everywhere, same as 190 vs 190 repeat. The time-base shift makes no visible difference in this
  cell (door state is restored from the save; particle systems reset on any backward jump, as on Retail). It is kept as the Retail-equivalent
  handling of other controllers (e.g. CLAMP/APP_INIT) that would otherwise see a jump back of ~106,000 s; no scene in hand exercises one.

## Files
- sheets: qs_a.png, qs_b.png, qs_192.png, scn_a.png, scn_b.png, scn_192.png, low_190.png, xcell2.png, xcell2_all.png, xcell2_r2.png, frz.png
- scripts: run.ps1, collect.py, sbs.py, mad.py, make_scenarios.py; logs\*.log
