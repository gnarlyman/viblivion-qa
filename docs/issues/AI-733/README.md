# AI-733: Skipped "ask Azzan" because he had just left the room

**Type:** AI Play / Planning. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_49` (moves 168 to 206).

**Seen:** Mazgra waited in the Fighters Guild of Anvil until eight o'clock to ask Azzan for a contract. By then he had got up and gone. She went on with the step behind it, "travel Norbert Lelles, if Azzan assigns the shopkeeper contract". Lelles had nothing to say, so she went back to Azzan, got the contract, and had to go to Lelles again. That took 4 minutes.

**Causes:**

1. The plan names people by reference. Since AI-545, a step with somebody who is not near begins with the way to them, but for that the harness needs their name. The index of names knows what kind of person a reference is, and not the reference itself. So "ask 00035743" was simply no move.
2. When the next step could not be done, the one behind it was taken as a matter of course, without a question to the decision model.

**Fix, for every character and both drivers:**

1. `PlaySession.name_of` finds the name of anybody placed in the game by the reference alone.
2. Only the plan's *next* step is a matter of course. With a later one at the head of the list, the decision model chooses.

**Tests:** `tests/test_rt_play_life.py`.
