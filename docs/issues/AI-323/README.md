# AI-323: potions were blocked near foes, and a placeholder give_up ended the session

- **Domain:** AI Play Issue (`AI-*`), healing (`src/vibqa/play/care.py`) and the play loop (`session.py`).
- **Session:** Haiku `20261219_164250_269e`, Vilverin, build 323. Ended `give_up` at model turn 66.

## What happened

- From t58 Haiku alternated `heal` and `evade` against a Bandit Ringleader 170-410 units away. Every `heal` was `unsafe`: `_Recovery.run` and `drink_potion` both start with the hostile-distance check, so the Weak Potion of Healing it carried was never tried.
- Two guarded attacks took the Ringleader from 88% to 39% (melee reach from AI-319 working), at a cost of 76 to 32 HP.
- At t66 it sent `{"type": "give_up", "reason": "placeholder"}` with `why` "... I will open inventory to drink the Weak Potion of Healing." The loop ended the session.

## Fix (harness)

- `_Recovery.potion_under_fire`: in a new game, when a foe makes healing unsafe, not swimming, and a potion may be carried, drink it with no foe-distance stop. Opening the inventory pauses Oblivion, so this is as safe as a player doing it. Spells keep the distance rule.
- `PlaySession._hasty_give_up`: a model `give_up` while alive is refused once if its reason is a placeholder (under 12 characters or a stock word) or a hostile is within 450 units. The hint says heal drinks a potion even with a foe near. A second `give_up` in a row goes through.
- Tests: `test_a_potion_is_drunk_with_a_foe_near_because_the_inventory_pauses` (fails on the old code), `test_a_placeholder_give_up_or_one_in_a_fight_is_refused_once`.

## Status

Harness fix in place; live check pending.
