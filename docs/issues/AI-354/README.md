# AI-354 — A skill promotion interrupts a duel

**AI Play / combat controller.** A skill promotion pauses the game and opens menu 1011.
The duel returned `menu_opened` with the target still alive. The old lab could then
count a win when the menu hid the target from the model.

**Status.** Fixed in the QA controller and verified on build 323.
This check covers returning to combat. The full gate run remains part of [AI-352](../AI-352/README.md).

## Evidence

The runs below started at `sig_p19_t00912` with 125.6 HP, the play_duel2 shim and a Scamp
followed by a Clannfear Runt in Testing Hall. Turn numbers refer to `turns.jsonl`.

| Session | Result |
| --- | --- |
| `duel_survival_ccperk_a1` | With recovery off, turn 147 returned `menu_opened`. Scamp `FF00205A` was alive at 45.3 HP in the [promotion dialog](a1_t0144.png). |
| `duel_survival_ccperk_b3` | At turn 84 the [same dialog](b3_t0082.png) showed a centered cursor while the game reported `[0, 0]`. A one-pixel move produced `[321, 241]`. The controller rechecked the dialog, clicked once and [regained control](b3_t0085.png) by turn 87 at 100.7 HP. At turn 401 [the Scamp](b3_t0398.png) had `dead=1`. |
| `duel_survival_ccperk_b5` | With the integrated controller and default settings, [turn 84](b5_t0082.png) reported a centered cursor. Combat [resumed at turn 86](b5_t0084.png). Scamp `FF00205A` had `dead=1` at [turn 366](b5_t0363.png). The Runt survived and the lab recorded a loss at 46.3 HP. |

In b3 the second fight started at 34.8 HP and ended immediately with `hp_low`. The Runt
was still alive at 75 HP. The lab recorded **one kill and a loss**. It did not heal
the player between these fights. The b3 run used the frozen 179-file package
`cd4dd99b6df0ff74954da9650b1f80b15ffede41a3fd54606c8e56e83434a2f4`.
The first attempt to test the integrated version, b4, lacked sandbox configuration
and exited before turn 1. The corrected b5 run used package
`dbec9f610a622b213e67589efe74059d0897cc5b8335c5579a14eb67ba9933f1`.

## Scope

Only a visible skill explanation and an unambiguous skill OK button qualify.
Quest updates share menu 1011 and must remain open. The controller releases the
shield, waits for the fade to finish and reacquires the target before attacking.
Tests cover the dialog and combat state in `tests/test_duel_promotion.py`.

## Repeating the test

Run from the QA checkout with a fresh tag and the build 323 checkpoint available.
The default enables recovery. Set `VIBQA_DUEL_RESUME_PROMOTION=0` for the control.

```powershell
.\.venv\Scripts\python.exe tools\duel_survival.py promotion_check scamp clannfear_runt --node sig_p19_t00912
```

Check `duel_survival_promotion_check/survival.json` under the AI session root.
The lab keeps health across fights, disables automatic post-kill recovery only
in this lab, and records the package and shim hashes. Exit codes are 0 for
survival, 1 for a loss and 2 for an invalid trial. A loss in the second fight
can still demonstrate a successful return from the first fight's dialog.

## Checking older combat results

The legacy driver could declare victory after a target disappeared. The audit
requires a raw `dead=1` observation for each spawned reference and a completed
session. Unconfirmed kills remain unverified. The counts below include all
attempts, including one invalid run each for q43 old and q45 recoil.

| Build 323 session prefix | Declared wins | Confirmed clears | Attempts |
| --- | ---: | ---: | ---: |
| `duel_q43old_dremora_caitiff_` | 21 | 21 | 24 |
| `duel_q43new_dremora_caitiff_` | 23 | 21 | 24 |
| `duel_q44off_two_caitiffs_` | 10 | 1 | 16 |
| `duel_q44proj_two_caitiffs_` | 9 | 1 | 16 |
| `duel_q45rec_scamp_` | 23 | 21 | 24 |
| `duel_q45any_scamp_` | 24 | 24 | 24 |
| `duel_q46off_scout_` | 12 | 11 | 12 |
| `duel_q46rel_scout_` | 12 | 12 | 12 |
| `duel_q46draw_scout_` | 12 | 12 | 12 |
| `duel_q47base_scamp_` | 24 | 24 | 24 |
| `duel_q47press_scamp_` | 24 | 24 | 24 |

Recompute both two-foe arms from the saved sessions with the following command.
Use the default of one foe for the other prefixes.

```powershell
.\.venv\Scripts\python.exe tools\duel_audit.py duel_q44off_two_caitiffs_ duel_q44proj_two_caitiffs_ --foes 2 --out var/duel_q44_audit.json
```
