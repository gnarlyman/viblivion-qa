# AI-497: Taps where a power attack does four times the work

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`clay_lab_2` struck 14 taps with a Steel Claymore for 60 damage and 69 health lost, and 6 power attacks for 102 and 19. 11 of the taps were
taken because the minotaur stood farther than 165 units away. The claymore hit at 200 to 250. `onward_try_049` killed zombies with 24 to 47
taps each, and not one power attack.

Over the 4,477 strikes recorded for the three characters:

| Strike into a recoil | Count | Damage | Health lost meanwhile |
| --- | --- | --- | --- |
| Tap | 2,007 | 3.4 to 5.0 | 1.2 to 1.5 |
| Power attack | 810 | 13.1 to 17.6 | 2.1 to 3.5 |

Each strike of a fight also costs 3 health outside of it. With that, a power attack is the better one against 21 of the 22 kinds of enemy
with five strikes of each, two to thirteen times. The rule compared only the health lost during the strike, so a tap that had cost nothing
so far beat everything. That decided 661 of 1,032 taps, and tiredness 247.

## Fix

- Both are compared with these 3 health added, and a power attack is tried twice on each kind of enemy first.
- The distance for it is 165, or 20 less than where her blows are known to land.
- The reach of a claymore comes from the game data, as that of a dagger already did.

## Evidence so far

`life_01_047` beat both minotaurs without help in heavy armor with an Elven Claymore: 8 power attacks into a recoil for 271 damage and 26
health lost, 9 taps for 77 and 43. That was before this change. `clay_lab_3`, after it, was lost like the runs before. Both minotaurs struck
at her all the time, and she spread her blows over both. Two strong enemies at once in the open stay an open question.

`duel.py` (`TURN_COST`, `POWER_SHORT`, `arm_reach`). Tests: `tests/test_play_duel.py`.
