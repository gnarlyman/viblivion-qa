# AI-play: led to and fro inside a gas cloud, session given up

**Domain:** AI play (harness), not a game bug.

**Seen:** `batch1_good_219` and `batch1_good_220` (Vindasel, cell `0001664B`), both ended "stalled". Gas grate `0002B62D` blows for 24 s at 5 health/s; its trigger `0002B395` fires again as long as somebody stands in it. Elara lost 147 health over nine "back to where it did not hurt" in a row, all inside the gas.

**Cause:** `hurting.observe` took the place *before the first loss it could explain* as safe. The loss began in a fight (explained by the crab), so after the fight the "safe" place lay in the gas. Looks at which the game had not run (same world frame) also wiped the count. Session 220 was loaded in the gas: there was no known safe place at all.

**Fix:** the safe place is the last one where a look cost no health (`combat_memory.unhurt`), whatever took health since. Looks with the same world frame are left out. With no such place known she is not led back and goes on.

**Replay of 219:** the safe place is now always (1924, 2283), before the gas; before, 12 different places inside it.

**Open:** a save made inside the gas (`219_t14760`) was offered as a starting point.
