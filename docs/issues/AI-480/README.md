# AI-480: The power for one hard fight a day is never used

**Status: FIXED on 2026-12-24 in code and tests, seen in four replays.**

## Seen

All three characters are Orcs. Their Berserk gives Health +20, Fatigue +200, Strength +50 and Agility -100 for 60 seconds, once a day. No
recording of them has a single use. `onward_try_044` died to the Ogre Chieftain of Redguard Valley Cave (decision 42), who had 31 of 220
health left. Her Strength was 57. The game counts it up to 100 for damage, so each blow would have been 40 percent harder.

## Fix

`powers.py` finds a power that strengthens herself for 20 seconds or more and is ready: 24 hours of the game since the last use, saved with
the career. The duel uses it when the enemies within 1,500 units have 150 health or more together, or the fight is being lost, and nobody is
about to strike. Not in practice fights. The Strength of that minute is taken out of what she can carry, or she would fill her pack after
the fight and then stand still with it.

## Replays

The same fight from the save before it (`onward_try_044_t02062`, scripted replies, the careers' settings, build 359):

| Run | Berserk | End | Her health | The ogre's health | Swings |
| --- | --- | --- | --- | --- | --- |
| berserk_on_5 | yes | killed | 85 | 0 | 7 |
| berserk_on_6 | yes | broken off | 19 | 51 | 8 |
| berserk_off_5 | no | died | 0 | 45 | 10 |
| berserk_off_6 | no | died | 0 | 103 | 7 |

Two runs each are few. The damage for each swing was 31 and 21 with it, 17 and 16 without. The fight is still a hard one: she blocked 3 to 5
of 13 or 14 blows.

`powers.py`, `duel.py` (`POWERS`), `session.py`. Tests: `tests/test_play_powers.py`.
