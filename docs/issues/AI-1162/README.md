**AI play issue.** `vanilla_new_evil_066` (Veyrala), Fort Farragut, turns 241-243.

**What happened:** Veyrala walked into a gas trap (46 health a second). The walk ended at 281 of 289 health. Then "The Purification names this place: somebody may come" waited right there, in the gas. 229 became 70, and when Veyrala was led out, 3 were left.

**Cause:** `hurting.observe` tells ground that hurts from a blow by how much one look costs: more than 12 % of full health is a blow. It did not ask how long the look was. Two looks of 68 and 213 frames cost 52 and 159 health, so steady harm passed for two blows, and "back to where it did not hurt" came after the wait instead of before it. Frames of the gap were also counted twice, which halved the speed of the loss.

**Fix:** what a look may cost grows with its length (`hurting.LOOK`, 30 frames); gap frames are counted once.

**Checked on recorded play:** it now turns back at seq 9326 with 229 health, before the wait (old rule: seq 9329 with 21). On 11 other sessions of all six careers' recent play, about 135,000 looks, neither rule fires: no false alarm.

**Related:** G-224, the crash in the same gas 80 seconds later.
