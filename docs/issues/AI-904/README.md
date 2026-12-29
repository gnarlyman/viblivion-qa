# {ID}: She looks on the ground for a body that lies up on a wall

**Domain:** AI Play Issue (harness). Not a game bug. Noticed by the user on `batch1_neutral_115` (Veyra), Fort Grief.

Looting the skeleton `000C572B` took 56 seconds and gave nothing. The game says where it is: height 629, about 260 to 330 above the ground she could walk on. When the walk to it failed, `skills.rummage` looked over the floor from four more places round the middle of its bones, 36 seconds of it.

That search is for bodies that came apart or slid away, and is worth keeping: in the last 22 sessions it ran 7 times and found the body 6 times, within 3 seconds each. Those bodies lay on her own level.

**Fix:** when the place of the body itself is 120 units or more above or below where the walk ended, the search ends. Nor is the floor looked over from right below or above a spot.

**Open:** nothing finds a way up to such a place when the path data has none.
