# AI-802: Forgot after a restart whom she cannot beat

**Type:** AI Play / Fighting. **Status:** fixed (`9b6336da`, #74), tests only. Found on 2026-12-27 in `batch1_knight_029` (Urzara), where it was a death.

**Seen:** `batch1_knight_028` fought Gable the Traitor with the Silver Shortsword, read "hopeless", and got away with 72 health. `batch1_knight_029` went on from a save in the middle of that flight. It knew nothing of him, attacked him with 124 of 278 health, and died after 38 seconds and 240 health of potions.

Gable's touch takes 4 health a second for 30 seconds and gives it to him (Absorb Health, `0003C391`). No shield stops that. In nine of ten fights, in six sessions, he got back between 48 and 230 health.

**Causes:**
1. The note about a lost fight keeps the level at which it was made, and lapses three levels later. A new loss kept the old level: 5, and she was at 13. So the next session threw the note away.
2. The weapon was written down, but not read again. Without it "you cannot kill it with what is in your hand" was never said after a restart.
3. The weapon in her hand was compared, not the one she would draw for this enemy.

**Fix, for every character and driver:** a new loss counts from the level she has now, the weapon is read again, and for an enemy that plain steel does not hurt the weapon she would draw is compared.

**Code:** `session.py` (`_now_at`, `_load_fight_memory`), `prospects.py` (`_stood`). **Test:** `test_play_retreat_chase.py`.

**Not solved:** how to beat him. The quest The Forlorn Watchman needs his key.
