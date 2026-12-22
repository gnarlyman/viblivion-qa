# Group 16 attacker audit

[AI-363](README.md) · Kvatch, build 323, save `kvatch_pregate_steel_clean_t00060`, trial `consistent_16` (`a02fdf5f9b2b`). All 126 files matched their recorded hashes. Counts below use `tools.kvatch_audit` and its confirmed-attacker rule. A hostile flag alone does not qualify.

**Two of three sessions passed from the save.** All 504 driver prompts matched the frozen goal and archetype. Each session had one autonomous attempt and a complete log. The trial's stricter requirement that every attempt succeed was unmet.

| Session | Model turns | Driver calls | Attackers confirmed dead | Minimum HP | Final HP | Outcome |
|---|---:|---:|---:|---:|---:|---|
| c58 | 313 | 316 | 29/29 | 18.397 | 171 | [Returned for the missing Scamp and closed the gate](../AI-362/navigation.md#live-check-in-group-16) |
| c59 | 8 | 8 | 2/3 | 0 | 0 | Died with `2039` alive |
| c60 | 177 | 180 | 27/27 | 5.437 | 174.932 | Closed the gate |

The built-in verdict for both wins was `unverified` due to assisted save origin. The audit checks survival and unassisted play from that save. Group 15 had [one win in three](comparison.md). The sample is too small to attribute the difference to either controller change.

## c60 closed the gate

All 27 confirmed attackers were dead before [the stone was taken](c60_t11392.png) at log turn 11629. The gate closed at 11631 with 174.932 HP. The session passed the one-life audit from the specified save. The built-in verdict was `unverified` solely because of the assisted save origin. The only remaining watch-list references were `205C` and `205D`. Neither had a qualifying attack in this run.

Four crossings drew one pursuer apiece back to cleared ground for a solo kill. The player brought `208F` and `2090` through `1D0E3` separately, `209C` through `1D118`, and `20AC` through `85FA0`.

The two crossing vetoes at model turns 131 and 132 both recorded `veto_hold` but neither produced a `duel_door_hold` or `duel_door_cover` action. The health minimum came during turn 132, [5.437 HP at log turn 9083](c60_t8915.png). A win with this little margin does not establish that the revised hold or healing rule improved survival.

## Why c59 ran out of room to heal

The extra forward move changed the starting position of the first attack by about 87 units. All three sessions began that attack with the same three hostile references, `2037`, `2039` and `203A`. Only in c59 did `203E` turn hostile during the opening duel. This happened during a chase at log turn 318, 252 steps after travel stopped. At that point `203A` was already dead. Four different foes appeared over the course of the fight.

| Log turn | What happened | HP | Distance to Scamp `2039` |
| --- | --- | ---: | ---: |
| [1040](c59_t1037.png) | The duel timed out. The Scamp had 29.1 HP. | 15.637 | 124 |
| [1048](c59_t1044.png) | Retreat with healing disabled ended in danger. | 5.637 | 208 |
| 1083 | Travel reached the model's stated separation goal. | 5.637 | 507 |
| [1091](c59_t1087.png) | Maximum separation. Line of sight remained open. | 5.637 | 864 |
| [1140](c59_t1136.png) | Health reached zero during a movement recovery step. | 0 | 114 |

The model explicitly cited the 60% threshold at turn 6. At turn 7 it chose travel option 0 to escape. That option still targeted the Blood Feast portal **14,442 units away**. Travel kept going for 92 steps. For 37 consecutive observations (1083–1119, spanning 396 world frames), the Scamp was over 500 units away. The player had at least 39.96 magicka in that interval. The controller did not yield for healing. The observations cannot establish that stopping to heal would have succeeded.

The duel lost 209.363 HP and restored 49 through seven mends. In the frozen controller `race_struck` increments each tick the rule suppresses an urgent heal. The 10 ticks in c59 and 11 in c60 do not measure successful strikes or distinct openings. The group contains no matched run with the rule disabled.

## Escape pause after group 16

`VIBQA_DUEL_ESCAPE_PAUSE=1` enables an early decision during outdoor travel when the situation controller selects `escape_via_travel` below its 35% health reserve. The flag defaults to off. The same travel index can still serve an ordinary trip. The [return guide](../AI-362/navigation.md) cannot arm an escape toward an attacker.

The walk yields `escape_reassess` when all pursuers initially within 500 horizontal units are accounted for and no live hostile remains within that distance. Missing observations do not establish separation. An eight-second simulation budget prompts a fresh decision if separation cannot be confirmed. Travel checks the budget between movement steps. Damage, hazards and new contacts retain their existing interrupts. The player still decides whether to heal.

### Recorded c59 replay

The replay fed the recorded model decision at turn 7 and the original physical observations through the situation controller and walking skill. Both versions matched the recorded movement kinds up to their stopping points.

| Setting | Last log turn | Steps | Requested frames | HP | Result |
|---|---:|---:|---:|---:|---|
| Off | 1140 | 92 | 940 | 0 | `hp_drop` |
| On | [1083](c59_t1079.png) | 35 | 356 | 5.637 | `escape_reassess` with 39.96 magicka |

The Scamp was 506 units away horizontally (507 in 3D), still in sight. A new decision was possible. Whether a heal would finish in time remains unverified. The group 17 replication uses the earlier frozen code.

[Group 17 door pursuit](c61.md) covers a separate case in which the player used raw movement after a crossing and the heal landed after control returned.

[Travel tests](../../../tests/test_play_travel.py) cover a loaded door, a distant door, a missing pursuer, two pursuers, damage, an existing gap, ordinary travel, the disabled flag and the attacker route. The [reflex test](../../../tests/test_situation_v1.py) checks that travel cannot immediately resume the paused action. Full suite 3,244 passed with one dependency deprecation warning. Ruff passed.
