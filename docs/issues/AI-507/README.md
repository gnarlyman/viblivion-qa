# AI-507: she saved her fatigue at the one moment a power attack pays

**AI Play / Fighting** · fixed in `src/vibqa/play/duel.py` (`SURE_SHARE`, `_power_floor`)

## What happened

A power attack needed 65 percent of her full fatigue, whatever it was for. In a long fight she stays below that, so she answered a
recoiling enemy with light taps. Strikes in the 90 newest sessions:

| Strike | Count | Damage | Health lost meanwhile |
|---|---|---|---|
| Tap into a recoil | 946 | 5.0 | 2.4 |
| Power attack into a recoil | 394 | 15.1 | 3.4 |
| Lunge at a waiting enemy | 100 | 12.7 | 8.9 |
| Lunge into its follow-through | 164 | 12.0 | 7.9 |

## Fix

A power attack into a recoil, a stagger or a drawn bow needs 30 percent. Lunges and power attacks at a waiting enemy still need
65 percent. They cost the same fatigue and more than twice the health.

## Checked in the game

Three zombies in Bleak Flats Cave, from the same save (`life_01_048_t01126`), two runs each:

| Floor | Health lost for the three | Outcome |
|---|---|---|
| 65 percent for all | 315, 341 | all three killed |
| 30 percent for all | 507, 490 | two killed, then the weapon broke |
| 30 percent into a recoil only | 218, 280 | all three killed |

Against the ghost Gable it made no clear difference (won 1 of 3, 3 of 3, 1 of 3). Those fights were decided by staggers, see
[AI-509](../AI-509/README.md).

`life_01_049` killed both trolls that had taken 199 of 267 health from `life_01_048`.

Test: `tests/test_play_duel.py`.
