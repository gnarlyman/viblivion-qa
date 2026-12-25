# AI-501: she could not walk out of ground that hurts

**AI Play / Walking** · fixed in `src/vibqa/play/hurting.py` (new), `trip.py`, `navguide.py`, `session.py`, `onward.py`

## What happened

`shara_after_066` had destroyed the four cursed Blades of Sancre Tor and went to the Shrine of Tiber Septim (Blood of the
Divines).

1. A message said: "Its entrance is blocked by some kind of enchantment." The walk went on by itself, because a message on the
   way does not end it.
2. The barrier takes 20 to 35 health a second. The walk ended after every step for the loss of health and went on, since a
   trap lay near: the barrier itself. She got 400 units into it.
3. She saw at once what it was and wanted out: "Back away before healing." `move`, `travel`, `heal` and `wait_hour` were each
   broken off after a quarter of a second, for the same loss.
4. She lost 160 of 267 health in 17 decisions. I paused the game with her still at the edge.

## Fix

- **Seeing it:** health goes down evenly for two looks in a row, with no enemy within 2,500 units, no harmful effect on her, and
  not in water. In the 150 newest recordings this fits eleven times: ten strips that she ran through for 1 to 23 health, and
  this barrier. No fight, fall or dart was taken for it.
- **Turning back:** a walk ends when the ground has cost a tenth of her health. The next step, without a question to the model,
  leads back along her own way to 150 units before the first loss. She stands still there for four and a half seconds, because
  no rest is allowed within four seconds of a loss.
- **Trying again:** the second request goes on into it for a quarter of her health, for a wider strip. From the third on she
  turns at the edge.
- **Moving in it:** a `move` that begins while the ground hurts is no longer broken off by it.
- **The message:** when it is about the place she is walking to, the walk ends and she decides anew.

## Checked in the game

From the save in front of the barrier (`shara_after_066_t01874`), with the same steps: survey, travel, back, travel.

| Session | Health lost | What happened |
|---|---|---|
| `shara_after_066` | 160 | still inside after 17 decisions |
| `ward_lab_1` | 45 on the first way in | back out in four steps. The second way in cost 55, a plain `move` led out |
| `ward_lab_2` | 124 | the trip still went on from hit to hit. Fixed after this |
| `ward_lab_3` | 46 | back out in five steps. The ghosts dispelled the barrier while she caught her breath, and the second `travel` arrived |

The save was made after the message, so its handling is only tested in `tests/test_play_onward.py`.

Tests: `tests/test_play_hurting.py`, `tests/test_play_onward.py`.
