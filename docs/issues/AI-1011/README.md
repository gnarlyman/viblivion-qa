**Type:** AI Play Issue. Incident #204, `batch1_neutral_184` (Veyra), Fort Bulwark, "Wisdom of the Ages" stage 30.

**What happened:** Four Stone Guardians must be turned to the middle by handles. Veyra pulled them 1, 4, 3 and 1 times, was refused at `0100143F` ("activated 3 times and nothing happened"), took the puzzle for solved, and went for a chest behind a wall that was still shut. Later it pulled more and turned a right one away.

**Causes**
1. The guide told the planner to count pulls. Earlier sessions had pulled too, a pull does nothing while the statue still turns (4.5 to 10 s), and each new plan lost the count. By the save (`batch1_neutral_184_t01854`) 1, 0, 2 and 3 pulls were really left.
2. The rule against useless activations counted a handle whose effect shows somewhere else as "nothing happened".

**Fix:** `play/turning.py` answers one question, how many pulls a handle still needs: turn per pull, time and goal from the script, the present angle from the save, plus the pulls since. Rows and `survey` hits show `pulls_left`. One `activate` makes all the pulls that are left and waits in between. The guide no longer gives counts.

**Check in a career:** all four statues right, the secret wall open, the chest `01001D12` reached.

### 2026-12-30: verified live
`batch1_neutral_185`: one use of `0100143F` made 4 pulls, one use of `01001440` made 2. The save `batch1_neutral_185_t01222` shows all four statues as done. Veyra went through the wall and reached the main chest `01001D12`; in `batch1_neutral_186` 3 of the 8 things were placed right by turn 32.
