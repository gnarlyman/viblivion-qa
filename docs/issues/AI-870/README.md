# Weapons are ranked by damage times speed, though fights are limited by openings

**Classification:** AI Play Issue. Not a game issue. Found with ticket #9 ("fighting in an oblivion plane, at level 30, with a dagger"). Build 398.

`Weapon.rating` is damage x swing speed. So a Daedric Dagger (19 x 1.4 = 26.6, reach 0.6) beats a Daedric Longsword (24 x 1.0 = 24.0, reach 1.0), and loot, shops, repairs and the hand all go by it.

But the characters strike in openings, not as fast as the arm allows:

| Session | Weapon | Swings a minute of fight | Health per blow that landed (median) |
| :-- | :-- | --: | --: |
| `batch1_good_083` | Daedric Dagger (19, speed 1.4) | 17.3 | 15.1 |
| `batch1_neutral_088` | Daedric Dagger (19, speed 1.4) | 19.5 | 15.7 |
| `batch1_knight_081` | Elven Shortsword (15, speed 1.2) | 18.3 | 11.4 |

The faster dagger is not swung more often than the shortsword. So damage per blow and reach should count for more.

It did Elara no harm so far: in `batch1_good_078`-`084` the only blade it came across that would be better by damage was one Glass Longsword (20).

**Open:** how much speed and reach are worth. There are no recorded fights with a longsword to take it from, so this needs trials in the fight lab, which is off.

## Fight lab, 2026-12-28: no clear loser among the three lengths

Same 54 fights as in AI-869, plain Daedric blades, Blade skill of Elara, 18 fights each. With the shield-first style in use (6 each):

| Blade | damage Ã— speed | Damage a second | per landed blow | Blows landed a second | Health lost |
| --- | --- | --- | --- | --- | --- |
| Dagger (reach 0.6) | 26.6 | 13.6 | 17.5 | 0.78 | 70 |
| Shortsword (0.8) | 25.2 | 13.0 | 17.8 | 0.73 | 64 |
| Longsword (1.0) | 24.0 | 14.1 | 21.4 | 0.66 | 56 |

The longsword is a little ahead on both counts, the opposite of our ranking, but the gaps are far smaller than the spread between fights. Six fights each do not settle it. The suspicion of this issue (a dagger is ranked too high) is neither confirmed nor refuted. What it would take: the same with about 30 fights per blade, only in the style in use.
