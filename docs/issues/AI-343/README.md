# AI-343: over-encumbered by a Burden poison, the agent chased and fled in place until it died

- **Domain:** AI Play Issue (`AI-*`), observation + action checks (`care.encumbrance`, `session._overloaded_move`).
- **Session:** Haiku `20261219_211839_69b6`, build 323, Charcoal Cave. `stop_reason: dead` at model turn 71.

## What happened

- A Weak Poison of Burden (+20, 12 s left) and a second Burden effect (+35, 6 s left) put the player at 275.65 / 275. An over-encumbered player cannot move.
- Haiku's notes said "Burden effect slowing me". It drank its last healing potion and dropped one cheap potion (still over), then only scrolled the inventory.
- Its moves "failed", so AI-317's trapped rule refused running (t64) and sent it to fight a Timber Wolf 130 units away. The `attack` (t70) ran 17 close-in and detour steps without moving into reach, with 0 swings. The wolf and a bandit took it from 30 HP to 0.
- Nothing in the model's view said it could not move or how much to drop. It only had `carry_weight` and `carry_capacity`, and the HUD line "You are over-encumbered."

## Fix (harness)

- `care.encumbrance(obs)`: from the shim's `possessions.carry_weight` / `carry_capacity` / `effects`. Over the limit, the model view gets `over_encumbered` with the amount over, the Burden total and when it wears off. It also gets an alert: you cannot walk, run, chase or flee; drop items (not worn gear) weighing at least the excess.
- `PlaySession._overloaded_move`: while over-encumbered in game mode, `move`, `travel`, `go_to`, `evade`, `retreat`, `rejoin_path` and an `attack` on a foe out of reach are refused with that alert. This check runs before AI-317's trapped rule. An attack on a foe within reach still goes through.
- Tests: `tests/test_play_retreat_chase.py::test_over_encumbered_player_is_told_it_cannot_move_and_what_to_drop` and `::test_moves_and_out_of_reach_attacks_are_refused_while_over_encumbered`.
