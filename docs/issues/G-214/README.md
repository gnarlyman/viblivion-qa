# Muurine survives the execution, and "The Lady of Paranoia" can't be finished

**Class:** Game issue. Probably also in the original game: UESP's page on Muurine lists "will not be killed by the execution", which makes the quest impossible to complete. That was read from a search result only (the page refuses automated reads). **Not checked on Retail yet.**

**Seen:** build 407, `batch1_neutral_152`, turns 1097-1133 (10:47 UTC 2026-12-30), about six hours into one game process. Incidents 101 and 102.

## What happens
Quest SE05, stage 130. Syl speaks, presses the button (`SE05SwitchRef`), and three markers cast `SE05ShockSpell` (300 shock damage, on target) at Muurine in the cage. Muurine's own script kills them when `IsSpellTarget SE05ShockSpell == 1`, and Syl then ends the quest.

In the bad run:
- `SESylRef.Speech` is -1 in the next save. Only the button script sets that, right after the three casts. So the casts were ordered.
- Muurine stands in the cage at (307, -3070, -1183), alive, 163 of 163 health, for the rest of the visit and in later ones.
- Nothing starts the casts again. Leaving and coming back or waiting for hours does not help. The quest stays at 130.

## How often
Four replays from the save just before (`batch1_neutral_152_t00963`), each in a fresh game, build 407: `labsyl_a` ended before the button was pressed. `labsyl_b`, `labsyl_c` and `labsyl_d` all worked: Muurine died, and Syl gave Ruin's Edge. In c and d the player talked to Syl in between, as in the bad run. So talking is not the cause, and the fault is not on every run.

## Not known
- Whether the bolts were fired and missed, or were never fired.
- Whether the long uptime or the many loads in one process matter.

## Steps to try in the game alone
1. `coc SENSHouseofDementia`, `setstage SE05 130`, go down to the torture chamber and stay by Syl.
2. Good: lightning hits Muurine, Syl talks to you. Bad: Syl goes to the button and back, and Muurine stays alive.

These steps have not been run yet. The save above is the proven start.

## Way out for a player
Muurine is no longer essential after the button (`SetEssential SEMuurine 0`), and Syl's script waits only for Muurine's death. By the scripts, killing Muurine through the bars should end the quest. Not tested.

## Retail `1.2.0416` vs `viblivion` Build `#407` A/B Verification (2026-12-30)

**Verdict: Confirmed Vanilla `1.2.0416` parity (Original Oblivion / Shivering Isles bug).** Six-hour process uptime is NOT required; fresh Retail `1.2.0416` and fresh `viblivion` Build `#407` (`qa-live-rc8`, headless shim, 100% events delivered) match across all four cases from checkpoint `batch1_neutral_152_t00963` (`days=270.528625`, `ticks=234786388`):

| Case | Scripted Timeline | Retail `1.2.0416` | `viblivion` Build `#407` | Result |
| :--- | :--- | :--- | :--- | :--- |
| **A (`stay_entrance`)** | Stay at `[176.2, 771.6, -818.1]` (~80 s) | `SESylRef` `[590.4, -3005.4]`, `Speech=3.0`, switch unpressed, Muurine essential (`0x93`), alive | `SESylRef` `[590.5, -3005.5]`, `Speech=3.0`, switch unpressed, Muurine essential (`0x93`), alive | **Match** (`0.15` u) |
| **B (`exit_reenter`)** | Exit `00013080` -> `Palace Grounds` `~14.5 s` -> re-enter `0001302A` -> wait `~46 s` | `SESylRef` `[585.8, -3013.3]`, `Speech=3.0`, switch unpressed, Muurine essential (`0x93`), alive | `SESylRef` `[585.4, -3012.0]`, `Speech=3.0`, switch unpressed, Muurine essential (`0x93`), alive | **Match** |
| **C (`palace_28s_reenter`)** | Exit `00013080` -> `Palace Grounds` `~28 s` -> re-enter `0001302A` -> wait `~20 s` | `SESylRef` `[671.5, -3071.6]`, `Speech=-1.0`, `open=1.0`, `timer=-0.0160`, `M1/M2/M3=0x00200000`, Muurine non-essential (`0x91`), **alive (`dead_flag=0`, 5 base effects)** | `SESylRef` `[671.6, -3071.6]`, `Speech=-1.0`, `open=1.0`, `timer=-5.4e-8`, `M1/M2/M3=0x00200000`, Muurine non-essential (`0x91`), **alive (`dead_flag=0`, 5 base effects)** | **Match — G-214 reproduced** |
| **D (`chamber_direct`)** | `player.moveto 00081731` (positive control) | `mode=2` (DialogueMenu force-greet) at `frame 3050` (`+2,170` frames post-teleport) | `mode=2` (DialogueMenu force-greet) at `world_frame 2300` (`+2,170` frames post-teleport) | **Match** (`+2,170` frames) |

### Root Cause & Evidence (from `.ess` / `.esp`)
- In **Case C** and `batch1_neutral_152/autosave.ess`, leaving `House of Dementia` (`00012F53`) to `Palace Grounds` (`000158C5`) for `~28 s` lets `SESylRef` (`0x000131C5`) finish `SE05SylPushSwitch` (`0x00081736`) and press `SE05SwitchRef` (`0x00054C87`) outside. Re-entering `House of Dementia` at `[161.2, 717.8, -818.5]` (`3,840` units from the cage) finishes `SE05ButtonScript`'s 2 s countdown:
  - `SE05SwitchRef`: `open=1.0`, `timer<=0`, `mySelf=0x00054C87`.
  - `SESylRef`: `Speech=-1.0`.
  - `SEMuurine` base (`0x00013BC5`): Essential bit `0x02` cleared (`0x93 -> 0x91`, `SetEssential SEMuurine 0` ran).
  - `SE05SpellMarker1/2/3` (`0x0008173A`, `0x00081739`, `0x00081791`): all carry `flags=0x00200000` (`CHANGE_OBJECT_EXTRA_MAGIC`, proving `Script::CastFunction` ran on all three markers).
  - `SEMuurineRef` (`0x00013BC6`): `dead_flag=0`, `doonce` unset, only 5 base/racial active effects (no `SE05ShockSpell`).
- Runtime projectile flight inside `MagicBoltProjectile` was not separately traced.
- Also note **Case A & B**: on both engines, staying at the entrance or re-entering after `~14.5 s` pauses `SESylRef` at `SEHerdirLeverMark` with `Speech=3.0` (`0x00081736`).
- **AI-play trigger (`batch1_neutral_152` `mturn=55`):** `survey "Torture Chamber"` while already inside `House of Dementia` returned exit door `00013080` (`Door to Palace Grounds`), causing Veyra to leave for `14 s` and trigger the bad sequence. Since `SEMuurine` is already non-essential (`0x91`), killing `SEMuurineRef` completes `SE05` (per `SESylScript` `EndGreetTrigger`).
- Artifacts: `scratch/g214_out/{retail,vib}_{stay_entrance,exit_reenter,palace_28s_reenter,chamber_direct}/` (`summary.json` + `.ess` saves + logs).

## Unofficial Shivering Isles Patch (USIP v1.6.2) Binary `.esp` Audit (2026-12-30)

- **Classification:** **Vanilla Data Issue (`SE05` scripting) / Original Oblivion `1.2.0416` Bug — NOT confirmed solved by USIP v1.6.2 for Case C.**
- **Changelog claim (USIP v1.5.4, 2014-06-30):** *"Muurine would not be killed by the spell during The Lady of Paranoia (SE05) because the game never removes her essential status before trying to kill her."*
- **Binary `.esp` diff (`Unofficial Shivering Isles Patch.esp` vs `Oblivion.esm`):**
  - `SCPT 0x00081738` (`SE05ButtonScript`): **Unchanged / absent from USIP.**
  - `SCPT 0x00019EC9` (`SEMuurineScript`): USIP added `SetEssential SEMuurine 0` **inside** `if ( IsSpellTarget SE05ShockSpell == 1 )` (and added `RemoveItem WeapClub 32767` for the separate Fight Club bug).
- **Implication for Case C:** In our Retail `1.2.0416` vs Build `#407` parity repro (exit to `Palace Grounds` ~28 s -> re-enter `3,840 u` from cage), `SE05ButtonScript` had **already** cleared `SEMuurine`'s essential flag (`0x93 -> 0x91`) and all 3 `SE05SpellMarker1..3` refs had cast (`flags=0x00200000`), yet `SEMuurineRef` never received `SE05ShockSpell`. Because USIP's `SetEssential` sits behind `IsSpellTarget SE05ShockSpell == 1`, **Case C is NOT assumed solved until re-tested live with USIP enabled.**

## Live Occurrence #2: `batch1_good_181` (Build `#408`, `raw_incident #203`)

- **Seen:** `batch1_good_181` (`mt=132..215`, Build `#408`, dedupe key `planner:engine_bug:00012F54:The Lady of Paranoia`, promoted to `G-214`).
- **Trigger:** At `mt=132` in `House of Dementia` (`00012F53`), Elara reported `"Muurine was behind it."` to Syl (`SE05` -> stage `130`). At `mt=134`, `survey "Torture Chamber"` returned `SPOT "The Lady of Paranoia"` (`[660, -3072, -1200]`, `dist=2886` inside `00012F53`), but at `mt=135` the model chose `go_to 00013080` (`Door to Palace Grounds`) and exited for `mt=136..152`, reproducing **Case C** (`SEMuurineRef` `00013BC6` survived in the cage at `mt=168`, Syl silent).
- **Follow-on (`mt=169..215`):** Following `shivering_isles.json` stage `130`, `attack 00013BC6` aborted after 1 strike (`outcome="friend_hit"`) with auto-`yield` (`mt=170..172`), aggroing `Syl` (`000131C5`) and `Anya Herrick` (`00013B45`) and leading to a guard arrest + `Pay Gold` (`mt=183..184`). During overnight `wait_hour` (`mt=192..194`), surviving `SEMuurineRef` moved to `House of Mania` (`00012F54`). Checking Syl (`mt=203..204`) and Muurine (`mt=205..214`) logged `raw_incident #203`; `quest_spots.broken` (`PR #270`) then released `SE05` so Elara moved on to `Una Armina` / `Ebrocca` (`mt=215+`).
