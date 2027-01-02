# What stands beside a shut door on her side was taken for being behind it

**Domain:** AI play (harness). Not a game fault.

`vanilla_new_knight_065` (Mograsha), steps 153-221, incident #734, "Unearthing Mehrunes Razor" in Sundercliff Watch. The Steward's door (`04001568`) asks "Who gathers stormclouds over Nirn?". The answer "Chimer." is only offered from stage 17 on, and the Small Diary in the Abandoned Knapsack (`0400156E`) sets that stage.

- The knapsack leans on the wall next to the door, on Mograsha's side: x 4466, the door x 4509, Mograsha x 4335.
- `skills.shut_door_between` knew a door only as a ball (middle and radius 183). The knapsack is 110 beside and 135 ahead, so the door counted as between. Each walk ended `gate_refused`, and after four the knapsack was given up for the session.
- What was left was the door itself, whose only answer was "<Say nothing>".

## Fix
`nav/leaves.py` reads from the model of each door which way its leaf stands (a third of the placed swing doors stand along the other axis, so no fixed rule works). A door that has her and the goal on the same side is not between them.

## Result (#571)
- Lab from `vanilla_new_knight_065_t03362`: `loot` takes the Small Diary, the quest moves on, the door then offers "Chimer.".
- Live with the OLD code, Mograsha got the diary at 065 step 269 after leaving and coming back in: from another angle the knapsack did not count as behind the door. So the fault depends on where one stands.
