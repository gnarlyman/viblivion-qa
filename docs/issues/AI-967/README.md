## What happens
Urzara died in Fort Bulwark (`batch1_knight_147`, turns 303â€“352, build 407) from a dart wall. The trap's trigger area (`010010BE`, 700 units wide) arms itself again after 6 seconds, so it shoots at whoever stays in there, 60â€“110 health each time. Every loss of health in that session happened inside the area. The foes left were a frost atronach 1,200 units off without a line of sight.

The harness blamed the enemy: it withdrew to a spot inside the area, healed, drank and waited there, and went from 359 health to 0.

## Cause
- `hurting` calls a loss "explained" as soon as any enemy is within 2,500 units, and leaves out losses above 12 % in one look.
- The area is known (`World.hazards`), but used only for the price of routes.

## Fix
`play/nav/traps.py` owns the question "is a trap firing at her because she stands here?": the area's script arms itself again (63 of 230 areas in the game data), she has lost health in it since she came in, and no enemy is within 250 units. Then the safety step of the arbiter leads her out by the shortest walk, a fight ends, and a walk through it is not broken off. At most three times per area.
