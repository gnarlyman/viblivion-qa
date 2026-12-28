**Classification:** AI Play Issue (not a game bug)

## What happens
`batch1_knight_051`, turns 140 and 142 (Serpent's Trail, build 397). Urzara has up to six enemies around her and chooses a move to cover (`evade`, options 1 and 2 of 3). Both end at once with `no_option`, 0 options left. She dies there a few moves later.

In 67 recorded sessions of the three careers there are 32 such moves:

| Result | Moves |
|---|---|
| went to the spot that was offered | 19 |
| went to another spot | 7 |
| no option left | 6 |

In `batch1_good_049` (turn 3238) she chose a spot at one end of the hall and ran to the other end.

## Cause
The offer and the move share only a number. `navguide.evade` works the list out anew from where the enemies are by then. An enemy close to her removes every option.

## Fix
`evade` goes to the very spot that was shown in this cell. When an enemy stands there by now, it says so.

## Not covered
The death itself had more behind it: she ran into the cave with a Minotaur right behind her and met a pack there (6.8 enemies on average in the last fight). The cover moves only cost her two of the last decisions.
