**Classification:** AI Play / Harness. Found through incident #201 (`batch1_neutral_183`, Fort Bulwark).

## What happened
The only way down through the second level of Fort Bulwark leads over a ledge with a chain of dart traps: about 1,700 units inside the area `0100155E` (714 x 679 units). Veyra walked on it four times. Three times Veyra was turned round in the middle, at 357 to 365 of 519 health, led back through the same darts (270 health for each try), and stood still inside the area to catch breath.

## Cause
Two owners answered one question. `nav/traps` knows the area from the game data and leaves by the nearest way, which from there is ahead (865 units). `hurting` took the even losses for a barrier like the one at the Shrine of Tiber Septim, spoke first, and led back along the own trail.

## Fix
- What a known trap area does is no barrier: `hurting` stays silent there. `nav/traps` alone says how to get out.
- One who has left the area often enough and can pay goes through without a stop in the middle.

Also: the guide says to order Herdir's questioning once and `listen` there until they speak. Elara left after 11 seconds and had to order it again.
