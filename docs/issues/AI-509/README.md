# AI-509: one stagger after the other, with a wall behind her

**AI Play / Fighting** · open. An experiment exists (`VIBQA_DUEL_CORNER=1` in `src/vibqa/play/duel.py`), off by default

## What happens

A blow that is not blocked can stagger her. She is pushed back about 100 units, and for 2.2 seconds she can neither block nor
strike. With free ground behind her that takes her out of reach. With a wall behind her she stays in reach, and the next blow
staggers her again.

496 staggers from about 135 sessions, by how far she was pushed back:

| Pushed back | Blows during the stagger | Health lost | Deaths |
|---|---|---|---|
| 0 to 30 units | 1.32 | 19.5 | 4 |
| 30 to 70 | 0.80 | 7.6 | 1 |
| 70 to 110 | 0.25 | 2.6 | 1 |
| more than 110 | 1.26 | 14.2 | 0 |

`onward_try_050` lost its last 98 health this way in 4.9 seconds against Gable the Traitor, `gable_h2` 86 in 5.9 seconds.

The spot 100 units behind her tells it in advance. With a mapped path within 60 units of it none of 196 staggers was stopped,
with ground she had walked on within 50 units 4 of 278. With neither it was about half.

## What was tried

With no free ground behind her she circles the enemy to the side that has some. Replays from the same saves:

| Fight | Rule | Result | Health lost per damage dealt |
|---|---|---|---|
| Gable, `gable_f1` to `h3` | off | won 5 of 9 | 1.62 |
| Gable, `gable_j1` to `j4` | on | won 2 of 4 | 1.64 |
| Three zombies, `zomb_c1`, `c2`, `e1`, `e2` | off | | 0.69 |
| Three zombies, `zomb_d1`, `d2`, `f1`, `f2` | on | | 0.69 |

Against Gable the share of the fight with a wall behind her went from 28 to 19 percent. That did not change the outcome, so
the rule stays off.

## Next

The stagger itself: a blow she blocks or that misses does not stagger. That belongs to the melee work in the arena
([AI-497](../AI-497/README.md)).

Tests: `tests/test_play_duel.py`.
