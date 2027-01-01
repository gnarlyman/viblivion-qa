**Classification:** AI play issue (rest of AI-1176)

## Problem
At many quest stages the only thing that says where to go is the quest's own target: one chest, shrine, altar or door with a name. The journal says "an old sack hidden in the bushes beneath the Great Oak", and neither the journal note nor `survey "<quest title>"` named the thing or its place. This concerns all dead drops of the Dark Brotherhood, the Daedric shrines to return to, and entrance doors of many quest places.

## Fix
`quest_spots` owns the question "where does this quest go on". It now also keeps the named chests, doors and things to use that a quest's target points at, when the condition is one exact stage (`Spot.named`). `quest_spots.marks` offers them in `vision.where_it_goes_on` as the very last choice, and only when the quest points at no person. `quest_spots.mark` tells them in the journal note.

## Check
Compared on the real map, for every quest stage with such a target, standing at one place: 108 stages got a pointer where there was none, 24 kept the one they had, 0 changed.

Not counted in a live career yet.

## Open
Creatures that only a target marks (the goblin shaman, the Wrath of Sithis) are left out.
