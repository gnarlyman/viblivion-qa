# AI-781: "89% to win" against an enemy she had just failed to hurt

**Type:** AI Play / Forecast. **Status:** fixed in code and tests, seen in `emma_lab_4` and `emma_lab_6`: after the first "hopeless" fight her list said that she cannot kill him with this weapon. Found on 2026-12-26 in `batch1_knight_010`.

**Seen:** Gable the Traitor healed 69 and 50 health in two fights, as fast as Urzara hurt him, and both fights ended as "hopeless". A few minutes later her list said "IF SHE FIGHTS: 89% to win, recommendation: commit". She fought him and died.

**Cause:** the forecast knew only what the game's data says about a kind of creature healing by itself. What she had seen in her own fight was used for some rules, not for the forecast.

**Fix, for every character and driver:**

- An enemy who healed as fast as she hurt it is marked as one she cannot kill, for as long as she holds the same weapon (`prospects.annotate`). With another weapon it is open again.
- With such an enemy near, the forecast says "disengage", 0% to win (`situation_v1/options.py`). The Tactics panel shows the same (`watch.py`).
- `rt-play` says how much health an enemy has, not only the share. "100% health" was said of a mage with 12 health in all ([AI-771](../AI-771/README.md)).

**Tests:** `tests/test_play_prospects.py`, `tests/test_situation_v1.py`.
