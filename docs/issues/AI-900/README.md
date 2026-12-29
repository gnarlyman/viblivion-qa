# {ID}: An empty staff taken for a full one

**Domain:** AI Play Issue (harness). Not a game bug.

Seen by the user on `batch1_neutral_110` (Veyra): fights on with a staff that has no charge.

## What happened
- Mankar Camoran's Staff (`000BE322`, 5,000 charge, 19 a shot) had **9** left when Veyra took it from his body: the first save after it (`batch1_neutral_110_t02398`) says so. He had used it up in the fight.
- `staffs.carried` counted 263 shots, those of a full staff, less the ones the harness had fired itself.
- t2833: taken in hand against a Xivilai. t2873: "The enchanted item does not have enough charge." Nothing read that line; a second try followed, and the result said `shots_left: 261`.
- t2902: taken again for the next Xivilai. t2910: putting it away was refused ("You cannot change weapons while attacking"), since the staff was still being drawn (body action 0) and `finish_blow` did not wait for that.
- From then on `ready_weapon` left the staff in hand, as it "had shots", and Veyra struck with it (t2972, t3065). The result also said that the dagger "came off in the fight: gear at 0%", which was not so.

## Fix
1. The charge in the save decides how many shots are left; between two saves the shots are counted down from it.
2. The line of the game ends the shooting at once, and the staff counts as empty from then on.
3. A change of weapons waits while one is being drawn or put away.
4. Who came into the fight with the staff in hand gets the best blade when it is empty.
5. Fewer than 3 shots: not taken in hand for a fight, and not kept from sale.
6. A blade that gave way to a staff is not reported as broken.
7. The line about the last weapon, which stays for a few looks, is not taken for one about the next.

## Open
Staffs are not recharged with soul gems (see AI-898).
