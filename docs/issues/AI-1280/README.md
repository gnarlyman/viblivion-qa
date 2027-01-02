## AI Play Issue — a door that opens to the key in the pack counts as out of reach

**Seen:** Brienne (`vanilla_new_good_069`, "Nothing You Can Possess") stood in Malada with the High Fane Key. Six surveys for the Carved Panel said `no_route`, "shut off by the Stone Door, and what opens it is out of reach from here". The planner then left the ruin for Bravil.

**Cause:** the Stone Door `00090AA4` is its own switch: whoever uses it with the key opens it. `levers._Floor.beside` gives one point to stand at, the one nearest to the switch. Here that is path point 140, which lies behind the door, 72 units away. The one in front is 115 away. So the door seemed to open only from its far side.

**How common:** four such doors in the game data with a path through them: Malada `00090AA4`, Lindai `000A787C`, and two gates (`0000C32B`, `00094EB3`). The nearest point decides by chance which side counts.

**Fix:** new `_Floor.stands`: a door that is its own switch can be used from every point next to it, on both sides. Used where the code asks who can open a gate (`openers`, `in_reach`, `shorter`).
