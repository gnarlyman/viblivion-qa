# AI-803: Struck for minutes at the one who heals, with two weaker enemies beside her

**Type:** AI Play / Fighting. **Status:** changed (`9b6336da`, #74), not shown to be better. Found on 2026-12-27 in `batch1_knight_032` (Urzara), where it was a death.

**Seen:** she attacked Gable the Traitor in the Captain's Cabin of the Emma May with 250 of 288 health. Two Ancient Ghosts (170 health each) stood beside them. In 170 seconds she struck 41 times, only at Gable, and never at a ghost. He got back 296 of the 516 health that it cost him. She drank 24 potions and was staggered in 360 of 1,505 steps.

**Causes:**
1. A fight stays with the first opponent in reach, whoever else is there.
2. The forecast counted what an enemy heals by itself, and not what it drains from her. Gable's touch takes 4 health a second for 30 seconds and gives it to him.
3. `batch1_knight_029` had lost to him, and she went back with the same sword. The dead hold no weapon, so the lost fight was kept with no weapon. The next look took the sword for a new one.

**Fix, for every character and driver:**
- An opponent who takes health back is left for another one in reach who would be down sooner. When he is nearly down, he is finished first.
- What a touch or a spell drains counts as healing. The numbers come from the game data: 68 kinds, among them trolls, wraiths and Dread Zombies.
- A lost fight is kept with the weapon it was fought with. An old entry without a weapon counts too.

**Not shown to be better in the game.** The same fight from save `batch1_knight_033_t02944`, 288 health:

| Session | Code | Gable | Ghosts | Her lowest health |
|---|---|---|---|---:|
| `gable_old1` | before | dead after 123 s | one dead after 150 s | 42 |
| `gable_m1` | after | 258 of 288 after 303 s | dead after 90 s and 256 s | 73 |
| `gable_m2` | after | 111 of 288 after 266 s | one dead after 32 s | 32 |

Both runs with the new code were cut off before the end by the time limit of the test. The order of the opponents did change, but the fight got longer. A comparison to the end, two runs with each code, was stopped with all other runs on 2026-12-27.

**Code:** `bestiary.py` (`drains`, `takes_back`), `prospects.py` (`takes`, `_stood`), `duel.py` (`_pick_opponent`), `session.py` (`_fight_arm`). **Tests:** `test_play_prospects.py`, `test_play_duel.py`, `test_play_retreat_chase.py`.
