**Domain:** Harness / AI play. Found in `batch1_neutral_211` (raw incident #456), Leyawiin Fighters Guild, decisions 277â€“312.

**What happened.** Veyra cast Heal Minor Wounds at full health to earn the last major skill gain of the level. Every cast was reported as `cast_unconfirmed`, the plan step counted as failed, and she walked from door to door between casts.

**Cause.** A cast counted when her magicka was lower afterwards, or when an effect of the spell was still active. A cheap heal of somebody unhurt leaves no effect, and the magicka is back before the next look (346 of 346, two seconds later). Her body did show the casting pose (`act` 2) each time.

**Fix.** The casting pose confirms an ordinary spell. Powers and scrolls are judged as before.

**Open.** `practice` was refused with `level_full`, since the Willpower bonus of this level is full. That is the rule on good levels, and no fault.
