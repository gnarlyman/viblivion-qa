# heal refuses as unsafe while a curse or poison drains health, although nobody is near

**AI Play** · `batch1_knight_062`, turns 9-16, Sancre Tor, 2026-12-28

**Seen:** two ghosts were dead and nobody was near. A curse of the Faded Wraith was still running and took about 1 health a second. Urzara had 136 of 354 health and full magicka (174). `heal` ended six times as `unsafe` before any cast, without a hint, and the planner asked for it again each time.

| Record | Curse left | Health before and after |
|---|---|---|
| 1141 | 16.2 s | 135.5 to 134.5 |
| 1147 | 14.4 s | 132.8 to 132.7 |
| 1163 | 9.2 s | 127.6 to 127.5 |
| 1169 | 7.4 s | 125.8 to 125.7 |
| 1310 on | over | 132.3 to 320.3, 19 casts |

One Heal Major Wounds gives 23 health.

**Cause:** `care.py` waits a moment before the first cast, and takes any loss of health in it for a blow. Only `unhurt`, before the wait menu, lets a slow loss pass (`SEEPS`).

**Why it matters:** under a strong poison she can only heal when it is over. Here it cost some 10 health and six decisions.

**Fix to make:** with no enemy near, a slow loss while a harmful effect runs is a reason to heal and not to stop. When `heal` does stop, it should say why.

Related: AI-267, AI-323, AI-518 (earlier refusals as `unsafe`).

## Verified 2026-12-28
Merged. Replay `lab_ai853` from `batch1_knight_062_t01137`, build 398, with 19 seconds of the curse left: one `heal` took her from 137 to 324 health.

## The refused heal, 2026-12-28
Silenced in Henantier's dream, `heal` answered "only a potion heals you" and `drink` answered "use heal" (`batch1_good_069`, model turns 48-88). Potions are kept until the character is nearly dead, and neither said so. Now `heal` is not offered while it can do nothing, and both give the reason and what helps: `wait_hour`.
