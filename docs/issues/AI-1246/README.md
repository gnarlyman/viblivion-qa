**AI Play Issue.** A session ends with `ValueError: tuple.index(x): x not in tuple` (`whereabouts._thing`).

Seen in `vanilla_new_knight_058`, 2027-01-01 18:21 MST, in a survey. A placed thing was taken from its place by nobody in particular (its record in the save names no holder), and no record of the save refers to it, so it is missing in the table of forms. The code looked its number up before it asked whether anybody has it. My own fault, from #547 (AI-1234); one in 190 or so sessions since.

Fix: such a thing is gone. Nobody has it.

**Correction:** "one in 190 or so sessions" above was not counted and is wrong. Counted: 6 career sessions have begun since #547 (17:00 MST), and 1 of them, `vanilla_new_knight_058`, ended this way. Each later session from the same saves can be hit in the same survey.

Merged as #553. The new test gives the same error with the old code. `vanilla_new_knight_059` ended the same way; 060 was handed over to the fixed code.
