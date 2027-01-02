**Question:** is the piece in hand still one to mend? **Owner:** `play/field_repair.py` (`_Visit.repair`).

Veyrala `vanilla_new_evil_132` steps 2-88 (2027-01-02): seven repairs in a row each brought one broken piece from 0 to 3-14 % and ended "condition_unconfirmed". The rest of the armor was not touched. In `vanilla_new_evil_131` it was the same before the fight with five Daedra in Rending Halls that killed Veyrala (gauntlets 0 to 14 %).

- A broken piece cannot be worn, so it lies in the pack. `_worn_gear` takes it in because it is in `session.broken_items`.
- The game now tells the condition after every click, and `broken_items` follows. After the first click the piece was neither broken nor worn, and the loop asked `_worn_gear` again.

Fix: the piece is chosen once; after that only its row in the list counts.
