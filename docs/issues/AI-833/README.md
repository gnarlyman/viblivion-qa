**Classification:** AI Play Issue (not a game bug). Seen on build 397.

## What happens
`batch1_neutral_054`, turns 172-178, Emma May (the ship at Bravil). Veyra comes aboard with 358 health and meets Gloom Wraiths with about 500 health each.

- Turn 176: two of them are 412 and 620 away, the door to the outside 388. She goes on, deeper into the ship.
- Turn 178: "Guarded on Gloom Wraith (it heals 4 health a second and you deal about 4: you cannot kill it with what is in your hand. Go past it or leave)". The decision model takes this very move, with 49 percent.
- Four wraiths come together. She takes 11 healing potions (660 health), kills none, and dies.

## How common
Decisions of all recorded sessions with an enemy like that within 900 units:

| She | Decisions | Dead in it | Dead within five decisions |
| --- | --- | --- | --- |
| attacks it | 7 | 3 | 3 |
| goes somewhere else | 183 | 4 | 31 |

The attacks may have been chosen in worse places, so this is no clean comparison. But the only kill among the seven was a step of the plan: a troll with 32 health left.

## Fix
As long as the list has a move that takes her away, it no longer offers an attack on an enemy that heals as fast as she can hurt it. A step of the plan stays. When enemies hem her in, she may strike as before (AI-790).

## Not covered
At turn 176 she went deeper with two of them near, although the way out was closer.
