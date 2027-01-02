**AI Play Issue.** Raw incident #567, `vanilla_new_knight_066`, "Clavicus Vile" at stage 47.

Mograsha had let Umbra keep the sword ("I'll leave in peace."). The journal said: go back to the shrine without it. The next step still read "It goes on once you have the Umbra. By the game data Umbra has it."

**Cause:** the quest's script takes the sword at every stage from 1 to 49, so `quest_things.waiting` named it at 47 too. Our data also has the way without it (stage 105, asks for exactly 47), but `_sooner` only counts ways to a *lower* stage than the thing's.

**Rule (`quest_things._left`):** when the present stage itself leads to another stage without any thing, and the thing is only asked for by a range of stages, she has chosen the way without it: it is not named.

**Counted over all quests:** besides this one it changes only `0002E5BE` at stage 5 (Umbacano's job declined: the talk with him is the next step, not the crown). `00036300` at 50 stays as it was, since both ways lead to the same stage.

**Live:** the planner followed the journal anyway. Mograsha went back at step 138, and the quest ended in peace at 00:58 MST, 2027-01-02.
