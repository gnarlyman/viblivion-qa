# A body that only tells its news at first was never searched

**Domain:** Harness / AI play (`play/loot.py`). Not a game bug.

**Seen:** incident #470, `vanilla_new_evil_058`, quest "A Mage's Staff". Veyrala searched the body of Zahrasha in Wellspring Cave once (turn 403): "I have found Zahrasha, who is dead", took nothing, `skipped: {"did not open": 1}`, outcome "done". It was never opened again.

**Cause:** the body's script uses the first activation for its quest message and calls `Activate` only on the next. Zahrasha carries the "Wellspring Cave Key". That key opens the cave's second door (`00053FB5`), the way to the grove with the Unfinished Staff. Without it Veyrala tried the cliff below the grove from turn 411 to 505 (about 12 minutes), with 20 blocked or abandoned walks.

**How often:** four of six "did not open" results in the last 60 sessions had such a message, among them Count Goldwine's body.

**Fix:** a body that answered with a message and showed no list is opened once more, in the same action.

**Still open:** the three targets at the grove are "unreachable this session"; the result "done" for a named body that did not open says too much; four waits "for changes at the obstacle" after each refusal (`rt_play/pilot.py`).
