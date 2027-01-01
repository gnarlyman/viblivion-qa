# A retreat indoors runs into parts of the cave nobody has seen

**Class:** AI play (harness), `play/getaway.py` (`_spot`).

## What happened
`vanilla_new_evil_067`, Leafrot Cave, step 394 (2027-01-01 09:07 UTC). Veyrala, 306 of 306 health, retreated from a Skeleton Guardian with two more undead behind it. The run went 4,100 units and ended between a Headless Zombie (57 units) and an Ancient Ghost (123 units). Neither had been in the list of who is near. 215 health were left then, and the fight that followed was fatal.

On the way a spell took 90 off the carrying limit (430 to 340) for under a minute. That was handled: two things dropped, free again after 5 seconds.

## Cause
The goal of a retreat is the point of the paths farthest from the **known** enemies. Whether anybody has been there is not asked.

## How often
211 sessions of the last 26 hours, retreats of 600 units or more, indoors:

| Ended on | Retreats | Beside an enemy not seen before |
|---|---|---|
| ground walked before | 11 | 0 |
| ground not walked before | 52 | 7 |

The sample is small.

## Fix
Among the points that are clear of all known enemies, those on ground already walked come first.

**2027-01-01, #473 merged.** `getaway._spot`: points clear of all known enemies and within 300 units of ground already walked come first. Replay of the recorded retreat with the real cave paths: before, deep into the cave; now, back to the entrance. Not yet seen in a live career.
