# ~~AI-51 — Pursuit across different tower floors~~

_Formerly H-241._

**Harness / QA Runner. Fixed locally on archived inputs, build 135 (`5a9f1a0`).** Session `20261215_204604_768f` used the Runed Portal at turn 1259, going from z=2,994 to 4,289 within The Blood Feast. On [turn 1300](route.png) movement yielded to a Dremora (`FF0009BA`) at horizontal distance 425 but 980 units higher. The direct attack controller followed the enemy's horizontal position over the [edge](fall.png). Target HP stayed at 20. The attack timed out while the player was still falling. The next physical input ended at z=−250 and [HP −225](landed.png).

Interior danger and travel checks now measure three-dimensional distance. A clean on-foot attack that would chase an indoor enemy well above or below reach yields before spell selection, weapon preparation or pursuit. It checks again during the chase. Swimming and a direct live target pick retain their usual attack handling. This cannot prevent all cliff falls.

Replaying turn 1300 reports no immediate hostile and returns `wrong_floor` with `dz=980` and zero frames on an explicit attack. [Controls](../../../tests/test_play_combat_magic.py) cover a foe above and below, a reachable slope, a moving target, an actual pick, water, exteriors and legacy attacks. The owner redirected the campaign to guild preparation during `MQ03_portal_01`, before a live retest reached the encounter. Resume at `20261215_204604_768f_t01211`.
