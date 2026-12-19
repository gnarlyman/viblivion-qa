# AI-276: Fight lab for repeatable hard fights (Clannfear Runt)

_Formerly H-473._

**Domain:** Harness / QA Runner & Scripts / AI play combat
**Status:** Harness fix in place. Lab results below; live check pending.

## Why

Haiku v17as (`20261218_222110_f87b`, t76-t86) died to a Clannfear Runt (base `0003E9CC`, 75 HP)
outside the Fort Ash area, and DeepSeek had lost to one before. One live death does not say which
tactic works, so the encounter was turned into a fight that can be repeated.

## How the lab works

- `vibqa play start --lab` (implies `--allow-console`) lets the driver also run
  `player.placeatme <id> <n>` and `player.restoreav <stat> <n>` through the `console` action
  (`v3.LAB_COMMAND`, `skills.console_run`). Ordinary sessions still allow `tcl` only.
- Each trial is a fresh external-driver session from Haiku's save at the door before the fight
  (`20261218_222110_f87b_t00921`, level 5, 144 HP). It spawns one Runt, walks toward it until it
  turns hostile, then repeats `attack` with one style until the Runt dies or the player falls
  below 35% of full HP (counted as a loss). Scripts: scratchpad `lab2.py`, `lab_summary.py`.
- `player.restoreav health 400` had no visible effect in this build, so trials do not share a
  session: each one starts from a reload instead.

## Results (4 trials per style; runs from one save were identical)

| Style | Wins | Lowest HP of 144 | Fight time | Casts / swings / blocks |
|---|---|---|---|---|
| melee | 0/4 | 21 (Runt at 14%) | 11 s | 0 / 16 / 0 |
| guarded | 5/5 | 117 | 53 s | 4 / 0 / 3 |
| backpedal | 4/4 | 130-131 | 37-45 s | 3-4 / 1-3 / 2-4 |

Sessions: guarded `20261218_225231_30c3` and the `lab-*` labelled sessions after it; results in
`lab_runt3.jsonl`.

## Changes

- New attack style `backpedal` (`skills.attack(backpedal=True)`): guarded blocking and casting,
  plus stepping back during each swing and waiting behind the shield while a foe closes in.
- `care.attack` style `auto` now fights a hostile, live creature with backpedal (outside water).
  People and non-hostile targets keep the previous path.
- The driver prompt describes backpedal and the lab result.
- Refined after the user said no to shared cross-model memory and suggested human tactics:
  back-pedalling while attacking, terrain the foe cannot climb, blocking, and persistence.

## Limitations and next steps

- Trials from one save are deterministic, so each style is really one or two distinct fights.
  Vary the start (distance, facing, low magicka) before treating the margins as general.
- Damage spells did most of the work. A no-magicka trial would separate footwork from casting.
- Terrain tactics (standing where the foe cannot climb) are not tried yet.

## Round 2: varied starts (30 trials) and a shield (10 trials)

`lab3.py` adds the foe and the opening: `near` (fight where it notices you), `behind` (back turned
once it is hostile) and `charge` (back away 1.5 s so it charges in). Foes: Clannfear Runt
`0003E9CC`, Timber Wolf `0001E5F6`, Boar `00097A17`, Mountain Lion `0001E5FA`, Bandit `00094048`.
Results in `lab_grid.jsonl` and `lab_shield.jsonl`. W/L and the lowest HP after an exchange (of 144):

| Foe | Start | guarded | backpedal |
|---|---|---|---|
| Clannfear Runt | near / behind / charge | W117 / W91 / W117 | W130 / W144 / W102 |
| Timber Wolf | near / behind / charge | W94 / **L28** / W118 | W66 / W118 / W119 |
| Boar | near / behind / charge | L14 / L14 / W59 | L21 / L14 / W59 |
| Mountain Lion | near / behind / charge | L27 / L54 / L27 | L27 / L26 / L23 |
| Bandit | near / behind / charge | W144 / W103 / W139 | W134 / W144 / W131 |

With a fresh Fur Shield worn: Boar 0/4 and Mountain Lion 0/4 (near and behind, both styles), but
the back-turned Timber Wolf went from a loss (28 HP) to a win with 121 HP in both styles. Boar hits
were about 22 HP unblocked and 17 blocked (Block 22).

Findings:
- Neither style wins everywhere: backpedal handles a back-turned start better; guarded was better
  in some face-on fights. `auto` keeps backpedal against creatures.
- The save's Fur Shield broke in v17r and was never re-equipped, so every lab block before the
  shield round, and every live block since, was made with the sword. `apparel` now reports
  `shield_not_worn` on every observation, with the Repair Hammer count.
- Damage is the limit against Boars and Mountain Lions: about 3 per swing (Steel Shortsword at 67%
  condition) and 10 per Cold Touch (about 24 of 88 magicka). The prompt now says not to turn your
  back, to wear a shield, and to avoid those two until stronger, or let them charge in from range.
- Backpedal waited 25 steps for a Boar that circled out of reach and timed out; it now waits at
  most `BACKPEDAL_MAX_WAIT = 4` steps in a row.
