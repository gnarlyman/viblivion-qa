**Domain:** AI play (harness). Not a game bug.

**Seen** in `vanilla_new_evil_100`, Nornal (`0001664D`), steps 120-152, quest "The Coldest Sleep". The session ended "stalled".

The Sunken Chest `0001755B` (-4064, -38, -259) lies behind the locked Gate `00025D59` (-3680, -32, -288) in a flooded passage. The gate takes A Rusty Key from Nornal Ageasel (Average lock, one try in 7 with Security 41).

1. **The chest's offer does not say so.** The survey gives the chest with its distance only. The planner concluded: "The Sunken Chest is only 486 units away in this pool, with no intervening door. Ignore the locked Gate and Rusty Key; they lead toward Ageasel instead." Five walks to the gate and back. Wanted: a target behind a gate that is known to be locked says which gate, which key, and where the key lies.
2. **Her own followers block the way out.** On the way to the key she hung for 50 steps at (-2920, -35, -152), the edge of the pool: the four Everscamps that follow her stood in the narrow passage before her (`frames/t0592.webp`, positions in turn 3185). "Someone stands in the way ... wait 3000 ms" does not help with followers, for they stand as long as she does. Wanted: go back some steps so that they come along and pass, then go on.
3. The blocked walk to the key also named the gate `00025D59` as what blocks it, which lies in the other direction.

The Everscamps themselves: see AI-1218 (the quest that ends them was dropped because of a stale warning).

## Seen again: `vanilla_new_evil_102`, incident #668 (2027-01-01)
Same gate, same four Everscamps. Five walks ended with "Someone stands in the way", and the session ended "stalled".

- **The spell.** Veyrala knows "Open Average Lock", and three plans were to cast it at the gate. It cannot work: nobody casts at a distance while swimming, and from dry ground a spell bursts on the surface (`MagicBallProjectile::Update`, water at -50, gate at -288). That was never said.
- **The picks.** One try in 6 with Security 49. Four picks are worth a try, Veyrala had three. The hint only said "more picks".
- **Followers.** They let themselves be pushed until the step in the floor at x = -2850. Two stand there side by side. At step 83 the same way was free, by chance. In the last 60 sessions of all characters all 32 such endings were these Everscamps, so the cure is the end of their quest (AI-1218); the armor fault that stood against it is AI-1223.

The texts about the spell and the number of picks are in the next PR.
