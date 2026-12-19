# AI-267: `heal` is never allowed while a foe is in view

_Formerly H-463._

- **Domain:** Harness / QA Runner & Scripts / AI play care
- **Status:** Harness fix in place; live check pending.
- **Sessions:**
  - Haiku v17v `20261218_164412_ec8a` (dead, t31).
  - DeepSeek v15aq `20261218_160217_8aed` (dead, t271; see AI-266).

## Evidence

Haiku v17v, t19-t30, against a Timber Wolf at 45% health:

| Turn | HP | Wolf distance | `heal` |
| --- | --- | --- | --- |
| t19 | 21.7 | 153 | unsafe |
| t22 | 10 | 78 | unsafe |
| t25 | 16 | 202 | unsafe |
| t27 | 16 | 153 | unsafe |

Each time the model reasoned that the wolf was "outside the no-heal radius now". The radius is
`skills.HOSTILE_NEAR` (450), much wider than striking reach. With no potion, and retreats losing to
a wolf that keeps pace, it never healed and died at the Bruma entrance.

## Change (`src/vibqa/play/care.py`)

- `risk(obs, radius=None)` takes an optional radius.
- `_Recovery.radius` replaces the default in `stop` and `regen_status`.
- `emergency(obs, goal)` holds when health is at or below `EMERGENCY_HP_FRAC` (0.35) of full, a
  hostile is inside 450, none is inside `EMERGENCY_RADIUS` (`ATTACK_REACH`, 140), and the player is
  not swimming.
- In a new game, `heal` then uses the 140 radius and stops after one landed cast (`partial`). The
  result carries an `emergency` note: one cast only, keep moving toward help or water.
- Tests (`tests/test_play_care.py`):
  - `test_critical_health_heals_once_with_a_foe_in_view_but_not_in_reach`
  - `test_no_emergency_heal_with_the_foe_in_striking_reach_or_at_moderate_health`

## Live check 1: Haiku v17w (`20261218_165156_0854`), failed

The emergency heal fired at t1101, t1107 and t1112, with the Timber Wolf 141-197 units away. Each
time the wolf lunged and bit during the attempt (31 to 18, 18 to 5, 5 to dead). Magicka **rose**
during the cast step (31.8 to 34.1), so Heal Minor Wounds never fired. Two problems:

- A lunging wolf reaches past `ATTACK_REACH`. `EMERGENCY_RADIUS` is now `2 * ATTACK_REACH` (280).
- **Open:** casting with a foe close by seems to be interrupted or never start. The cause is not
  established. It might be the hit stagger, or a draw or attack animation still running.

## Follow-up: last stand (DeepSeek v15bb)

DeepSeek v15bb (`20261218_185342_52e7` t92-t96) was refused as `unsafe` at 19.6 of 148 HP (13%).
A Timber Wolf was chasing it inside the 280 emergency radius. It died at t96 after a manual
`press cast`. A wolf cannot be outrun, so a cast that may be bitten is better than none.

- At or below `LAST_STAND_HP_FRAC` (15%), with a foe in striking reach, `heal` allows one cast or
  potion and returns `emergency` with "Last stand".
- Test: `test_last_stand_heals_once_with_the_foe_in_reach_when_nearly_dead`.

## Live check v15bf: Dremora Churl death in the Kvatch tower

DeepSeek v15bf (`20261218_194805_a600`, goal `find_heir`) got past the walkway (AI-273) and into
the Corridors of Dark Salvation, then lost to a Dremora Churl (health 77).

- Its touch casts landed no damage: `target_hp` was unchanged at t4 (77 to 77) and t73 (44 to
  44), though magicka was spent. So guarded fell back to the sword. Cause not yet known (a miss or
  a dodge).
- At t70 (39 of 148 HP, 26%) `heal` was refused because the Churl was within 280. That is above
  the 15% last-stand threshold.
- At 2 HP (t74-t79) the model spent six turns on `snap_pathgrid`, inventory menus and `console tcl`
  before `heal`. The t80 last-stand cast came too late (`interrupted`; it died).
- It carried 19 kinds of alchemy ingredients and alchemy equipment, but no potion. Next run:
  DeepSeek v15bg `20261218_200035_3194` on `field_alchemy`, from `20261218_191048_39dc_t00843`
  (the camp outside the gate), to brew healing before going back in.

## Follow-up: finish a badly hurt pursuer (Haiku v17as death)

Haiku v17as (`20261218_222110_f87b`, t76-t86) went after a Clannfear Runt at full health (144 HP),
lost 55 HP in the first exchange, then retreated with self-heal six times. Heal Minor Wounds was
cast on each retreat, but returned less than one of the Runt's hits. The Runt kept pace (91-154
units behind) at 41% and then 29% health. Because the fight ledger had marked it too strong, the
`retreat_failing` hint said "Do not turn and fight". Haiku died at -25 HP.

- `_watch_retreat` now says to turn and finish the pursuer with damage spells and guarded melee
  when its health is at or below 45% (`RETREAT_FINISH_FOE`), even after a lost exchange. The
  v17s boar (still at 82%) keeps the old advice.
- Test: `test_a_failing_retreat_from_a_badly_hurt_pursuer_says_finish_it`. Restarted as Haiku
  v17at `20261218_223929_3204` from `20261218_222110_f87b_t00921`, saved at the door before the fight.
- Still open: DeepSeek has lost to a Clannfear Runt too, but fight memory is per model, so Haiku
  did not know. A shared, cross-model danger record waits for the user's decision.

## Follow-up: heal through a standoff (Haiku v17av)

Haiku v17av (`20261218_230515_f8ca`, t4-t8) started at 42 of 144 HP and asked to heal five times
while a Boar stood still 274 units away and lower down. Every heal was refused as `unsafe` and
the run stalled after 9 turns.

- `care.heal` remembers a refused heal (HP and the nearest hostile's distance). If the next heal
  finds no health lost and the foe no more than 25 units closer, it casts unless the foe is in
  striking reach, and the result says `standoff`.
- Test: `test_a_heal_refused_while_the_foe_stands_off_is_allowed_next_time`. Restarted as Haiku
  v17aw `20261218_230933_3212` and DeepSeek v15bu `20261218_230933_c7e6`.
