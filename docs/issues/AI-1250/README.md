**Class:** AI Play issue (harness, `play/preparation.py` `ride`).

**Seen:** `vanilla_new_good_065` steps 334-337. Brienne left Vahtacen for the Imperial Bridge Inn, with about 98,000 units to go. The map was refused ("You cannot fast travel with enemies nearby"), and they ran nearly the whole way on foot. The records show a look after 30,331 units and the next one 45,000 units later, when no stop on the map spared enough of the way any more.

**How the game decides** (`PlayerCharacter::CanFastTravel`, `IsPlayerCharacterInCombat`, build 417): it keeps a list of those who fight the player. As long as the first of them is still fighting, the map stays shut, however far away they are. At both refusals nobody hostile was within 4,000 units.

**Cause on our side:** each refusal doubled the way to the next look: 4,000, 8,000, 16,000, 32,000 units and so on.

**Measured** (700 chapters of the last two days, 1,509 looks, 119 refused). The next look after a refusal, by the time passed:

| seconds | map open | refused again |
| --- | --- | --- |
| up to 15 | 5 | 19 |
| 15-30 | 3 | 39 |
| 30-60 | 3 | 13 |
| 60-120 | 9 | 8 |
| more | 4 | 0 |

One look takes 2.6 s (155 frames).

**Fix:** the way between two looks grows to 8,000 units (about 40 s on the run) and stays there.

**Open:** who of the enemies kept Brienne "in combat" so far from the ruin is not known. Two wraiths that could not get out were left behind in Vahtacen.
