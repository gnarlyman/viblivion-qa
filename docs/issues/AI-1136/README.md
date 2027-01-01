# A plan's step still runs after what it was for has come about

**Domain:** Harness / AI play (`rt_play/pilot.py`, owner: agy).
**Found by:** passive watch, `batch1_knight_209` (Urzara), turns 795 to 797, 2027-01-01 01:31 UTC.

- Turn 795, `listen {"endure": true}` beside Tooth-in-the-Sea: the trial of breath was passed after three game hours ("You have passed your test. Well done.").
- The plan had a second step: `listen endure`, "Continue the uninterrupted trial if the first interval times out". It ran all the same, for up to six more minutes under water, with nothing left to wait for.

**Cause:** steps have no condition that the code can read. "If the first one times out" is only text in `why`.
**Idea:** when a step brings quest news that ends its quest, or ends its stage, the later steps of the plan for that quest are asked for anew instead of being run.

Cost here: about six minutes. Not fixed.
