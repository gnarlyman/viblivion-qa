**Classification:** AI Play issue. Not a game bug. Files: `rt_play/pilot.py` and the plan steps (owner: agy).

## What happened
Veyrala (`vanilla_new_evil_127`, steps 45 to 52) walked past a pack of Daedra in The Sightless Grotto and came out by the Oblivion Cave at (81437, 67930) in the Realm of Peryite. The goal, "Soul of Maren the Seal", was 2,495 units away and no enemy was listed. The plan's next step was still "travel Oblivion Cave to Realm of Peryite past enemies. Take the remaining forward exit". Veyrala looked for that name, was offered the cave door 34 units away, went back in to the pack and died.

## Cause
Veyrala had just come out by that exit, on a later step of the same plan ("travel Soul of Maren the Seal"). The earlier step, whose purpose was to get out there, was not taken as done.

## How often
Newest 90 sessions, 5,253 doors: 18 times a character went straight back through the door after a plan step that looked for a door or an exit by name. By the texts most of these look intended. This one is the only clear case, so it is rare, but it cost a life.

## Idea
When a later step of the plan has been carried out through a door, the earlier steps that only served to get there are done. Or: a step that names a door is done once the character has come through it.
