**Classification:** AI Play Issue (harness knowledge gap). Not a game bug. Follows AI-1088 (the stairs below the pillar).

**Seen:** `vanilla_new_good_046` (Brienne), raw incident #422, Vahtacen Lorsel, turns 282-360. The Ancient Elven Helm was "shut off by the Hidden door, and no switch for it is known". The character looked for switches, fell into the spike pit several times, even stood on the right pressure plate, and then left the ruin.

**Cause**
- The pressure plate `0004D475` opens the wall `0004B800` 6 seconds after somebody steps on it. Its script calls the wall by name: `MG10TrapWallPathREF.playgroup forward 1`.
- The harness read only `.activate` for plates, and `playgroup` only for walls that carry no gate script of their own. So this wall had neither switch nor plate.
- Such a wall never learns that it has moved. Its own variable `open` stays 0, and every save would have called it shut again.

**How many:** 10 gates in 6 places: Vahtacen Lorsel (5), Anga (2), Nornal (1 of 4), Battlehorn Castle, Vanua, Gardens of Flesh and Bone (1 each).

**Fix**
- `play/nav/moved.py` (new) reads what a script moves by name: for whoever uses it, steps near it or walks into it, at once or later.
- The plate, switch or zone is now what opens the gate. The save is asked for the variable of that thing, not of the wall.
- A slow wall is waited for like a drawbridge (`levers.coming_down`).

**Evidence**
- `lab_lors2` from `vanilla_new_good_046_t09924`: one `travel` stepped on the plate, waited, went through the wall and both trap rooms, and ended at the hall of the helm.

**Open**
- Not yet seen in a live career.
- Three gates of Nornal: its four levers move them forth and back in turns. That is a puzzle and is left out.
- "Watch for changes at the obstacle" is chosen several times in a row without an obstacle.
- The route in the first room leads past the spike pit, and the character fell in 6 times.

- **Corrected counts:** 11 gates in 6 places (not 10), and the character fell into the pit 7 times (not 6).
