# ~~AI-46 — A downhill pursuit ignored a confirmed nearby target~~

_Formerly H-236._

**Harness / QA Runner. Fixed locally, build 135 (`5a9f1a0`).** The approach controller measured the distance from the player's eyes to a point just above the target's feet. On a slope this could keep the player chasing a moving target through an opportunity to use a learned touch spell.

## Archived control

`MQ03_gear_03` turn 754 started with [Stunted Scamp `FF000927` under the crosshair](pick.png). It was alive, hostile, 134 units away horizontally and 24 lower. Actual reference distance was 136. The controller's estimate was 175, above the assumed reach of 140. The character had Cold Touch selected and 80 magicka. The controller advanced and adjusted the view instead. The first attack ended at turn 776 with the scamp still at 40 HP and the player down from 94 to 76. A later close approach did reduce its HP.

Replaying turn 754 through [the controller](../../../src/vibqa/play/skills.py) first reproduced `close_in`. It now requests one cast without changing the verified aim. Removing the pick restores `close_in`. [Tests](../../../tests/test_play_combat_magic.py) also reject an unrelated pick, excessive distance, a friendly actor, insufficient magicka and a different selected spell. Whether the spell lands still depends on the game.

## Survival

At 5 HP the driver [checked the potion tab](empty.png). Only Weak Potions of Sorcery were present. It died after resuming play. This does not establish that earlier casting or additional armor would have prevented death. Recovery `20261215_201230_e1ff` survived the first fight with 11 HP on the earlier code.

The [inventory helper](../../../src/vibqa/play/belongings.py) reports one observed instant self heal at half health or below. It ignores food, missing stock, delayed effects and hostile effects. The driver still chooses whether to use it. [Safe recovery](../../../src/vibqa/play/care.py) favors verified learned healing magic above half of observed maximum health to preserve emergency supplies. See the [inventory](../../../tests/test_play_belongings.py) and [healing](../../../tests/test_play_care.py) controls.

## Live check

In `MQ03_supply_02` turn 726, the [confirmed scamp](picked-slope.png) was 142 units away. The old estimate was 168. The cast reduced magicka from 80 to 54.812 and the scamp's HP from 40 to 27. At turn 732 another cast at a reference distance of 128 and an estimated distance of 156 took 25.4 magicka. Ilend was also fighting. Only the observed costs and target changes are established.

The next inputs at turns 727 and 733 came 72 and 61 world frames after the preceding cast. Both gained magicka instead of spending any. A later adjustment allows a short recovery before consecutive casts, targeting 105 frames from the prior cast when the world clock is available. It checks the target, cost, HP and menu again before proceeding. This is a controller setting, not a measurement of the game's cooldown. [Controls](../../../tests/test_play_combat_magic.py) cover changed target, death, interruption and injury.

In `MQ03_tower_01`, turns 56, [58](repeat.png) and 64 each spent 25.4 magicka. The last two casts came 106 and 152 world frames after their predecessors. The same scamp (`FF0009B5`) went from 40 to 27, 14 and 1 HP. The attack ended in a kill on turn 68.

The next fight started at 73 HP. The controller kept attacking after crossing half of maximum health at turn 100 and returned control at 35.3 HP on turn 114. It previously measured half of the HP at the start of each attack. The controller now also yields on crossing half of maximum health, falling back to the observed peak. The driver can still choose another attack below half, as in the successful finish at 17 HP on `20261215_203237_3dfe` turn 547.

In `MQ03_supply_03` turn 1235 the stop returned control at 49.994 HP. The driver opened [inventory](before.png) and used its last healing potion on turn 1238. HP rose to 84.994 and [the stack disappeared](after.png). It killed the Dremora on turn 1304. Separately, `MQ03_halls_01` turn 590 ended a fight with 51.9 HP, 10.9 magicka and a second scamp nearby. The driver died with both magicka potions still held. Replaying the [observation](low-magic.png) now offers a verified instant source of 50 magicka, count two. The [inventory checks](../../../tests/test_play_belongings.py) withhold that advice in safety, in menus or with uncertain effects.
