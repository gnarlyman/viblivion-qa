# AI-1191: A person's hours in the open land are left out, and nobody knows when a house is unlocked

**Domain:** AI play (harness). **Found in:** `vanilla_new_knight_050`, raw incident #592.

## What happened

Mograsha had all six bear fangs for Thorley Aethelred ("Bear Season") and stood at his locked farmhouse eight times in five game days: at 9, 12, 17, 8, 8 and 9. The note at the door said "They are there at all hours, so waiting does not bring them out. Find a key." They gave the quest up for now.

## Causes

1. **Hours in the open land were dropped.** Thorley is with his sheep from 9 to 18, 900 units from the door. That spot is open land, which has no name, and `World.schedule` left out every hour without a name. 386 of 5,555 hours of the day were lost this way. `World.routine` lost them too, as open land has no door.
2. **Nobody knew when the door is unlocked.** Packages say when somebody locks and unlocks their doors (flags of `PKDT`). Thorley: locked 0-6 and 9-18, unlocked 6-9 and 18-24. Mograsha found the door open at 21:18 and at 21:57. At 21:57 they stood before it, and waited until 8 in the morning as planned.
3. **Saves name only the land for people outdoors**, and the "she has looked there already" check compared that with cells, so it never held for people outdoors.
4. The walk said "activate it now" in front of a locked door.

## Measured

267 people lock their doors. In 420 recorded sessions doors seen in hours that the data calls unlocked were open in 1,467 of 1,731 cases (85 %).

## Open

- Thorley did not leave the house on those two days: the saves have him at the same spot from 9:01 on one day to 12:31 on the next, and with the sheep at 14:30. Of the people in visited houses, 13 of 141 were not where their day puts them, of all others about 4 %. Not proven to be a fault of the game.
- When the planner has said "wait until 8" and the door turns out to be open, the plan still waits.

## Merged (2027-01-01)

#493: hours in the open land keep their spot, the door hours are told at a locked door, people outdoors are compared by cell, and the walk says when the door is locked. Correction to the above: it was four game days, not five.
