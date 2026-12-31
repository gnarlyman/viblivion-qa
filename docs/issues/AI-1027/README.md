**Class:** AI play issue (harness), fighting. Minor. Incident 227, `batch1_good_183`, Vilverin Canosel (cell `000463F5`), build 408.

## What happened
Model turns 214 and 215: the attack on a Dread Zombie (`FF00A97E`) ended `stuck` twice at (-4907, -11040, -2667). Elara stood in the corner between the wall and the open leaf of the gate `00049BBA`, and the chase of the duel pushed against the leaf (frames `t3400`-`t3421`), about 20 s in all. The zombie stood 295 away and did not come, and the only way to it that the paths know leads through the gate.

The `evade` right after it got out: the walker shuts such a gate, steps through and opens it again (`gates.attempt`).

## Cause
The chase of `duel.py` walks by itself and knows nothing of gates.

## Idea
Let the chase hand such a leg to the walker, as part of the fight layer plan. Not a rule of its own in `duel.py`.
