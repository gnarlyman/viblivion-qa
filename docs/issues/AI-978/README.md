**AI Play Issue** (incident #115, `batch1_neutral_168`, Vitharn Keep, from turn 423)

Veyra needs Althel's Arrows (`00012D23`) from the armory of Vitharn Keep. Its door `00053025` has a Hard lock and is marked as a crime. Veyra stands before it and does not get on.

1. **Every walk that starts at the door ends at once as `locked_door`**, also one that leads away from it, such as to the bailey door `00018B18`. The first path point is the nearest one, and that lies behind the door: from (-7649,-4695) it is (-7705,-4646). The way seems to cross the door (`skills._through`).
2. **The key that lies in the keep is not named.** `locks.whereabouts` knows people and chests that hold a key, not a key that lies in the world. The Vitharn Armory Key `00052252` lies there as `00095269` at (-11362,-8058,-198). Veyra only reads that Bat gro-Orkul has it.
3. **Nothing follows on "activate it now".** `go_to 00053025` arrived three times with the plan to pick the lock (63 picks, 81 in 100). `onward._may_pick` allows load doors without a crime mark only, and no such move is offered, so the plan's next step is taken instead.
