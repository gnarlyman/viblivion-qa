# AI-753: Fights with enemies that heal as fast as they are hurt

**Type:** AI Play / Combat. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_60` and `rt_shara_61`.

**Seen:** Shara died twice in the last hall of Miscarcand. The first time she fought three Dread Zombies at once for 71 s and none of them fell below 70% of its health. Before that she had struck a single one 59 times in 200 s: it lost 1,031 health and healed 879 of it. The forecast for the last fight said "18% risk of death, costs about 20 health".

**Cause:**
- A Dread Zombie heals 5 health a second by itself, a troll up to 3. The game's data says so. The harness read only that they heal, not how fast, and no part of the fight used it.
- The forecast took 14 health a second for everybody's blows. In 2,350 s of recorded fights it was 5. Late in Miscarcand her dagger was worn down and out of charge, and its blows fell from 38 to about 20.
- The check during a fight that asks "can I still win this?" counted every blow, but not what the enemy got back.

**Fix, for every character and driver:**
- `prospects.py` keeps what she deals and loses a second in her latest fights. It is saved with the game.
- An enemy that heals as fast as she hurts it is marked so in the list of what is near, and in the text of the moves that attack it.
- When all enemies near would cost more health than she has, potions counted half, one line says so.
- Nobody is "pulled away to be fought alone" when it would not fall alone either.
- During a fight, what enemies get back is subtracted. After 25 s without a chance the fight ends as `hopeless`.

**Tests:** `tests/test_play_prospects.py`, `tests/test_duel_kinds.py`.
