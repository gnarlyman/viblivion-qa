# A lock cannot be opened with a scroll or spell: the plan's step is dropped without a word

**Domain:** Harness / AI play (`quest_uses.cast`, `quest_uses.castable`, `locks`). Not a game issue.
**Found by:** soak incident #428, `batch1_good_208` (Elara), Agarmir's House, 2027-01-01 01:36 UTC, turns 237 to 268.

## What happened
- The quest "Unfriendly Competition" leads through Agarmir's basement door (0001D04F), a Hard lock. At Security 30 one try in 22 opens it, and Elara has 13 picks. `menu_select Auto Attempt` was rightly refused.
- The plan said: use the scroll "Open Very Hard Lock". The step `cast "Open Very Hard Lock"` was never offered and never run. The next steps ("travel Macabre Manifest") had no route.
- Elara opened and closed the lock menu three times, waited eight times "for changes at the obstacle", and left the house.
- Earlier, at turn 196, the step `cast "Open Average Lock"` for the front door went the same way.

## Cause
`castable` knows four things: a quest's own spell, something a quest wants struck, a spell or power for herself, a scroll for herself. A spell or scroll with the effect Open is none of them, so the step counts as impossible and is passed over.

## What is wanted
One owner for "what opens this lock": picks, or the weakest scroll or spell with the effect Open that is strong enough for it. It is used on the lock in front of her, under the same rules about crime and onlookers as picks, for doors and containers, for every character.

## State
Not fixed yet. In work after AI-1115.
