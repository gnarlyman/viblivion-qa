# AI-337: the trapped rule sent Haiku at an Imp that was not chasing it

- **Domain:** AI Play Issue (`AI-*`), action checks (`session.py` `_trapped_flight`, from [AI-317](../AI-317/README.md)).
- **Session:** Haiku `20261219_200506_b56c`, build 323, on the road to Chorrol near Breakneck Cave.

## What happened

- t8-t13: travel legs ended `hostile_near`, `hp_drop` or `timeout`, and heal `unsafe`, with a Boar, then a rat, about. HP 129 to 88.
- t14: travel was refused: "Running is not working: 5 of your last 6 escapes or heals failed... Fight: attack Imp (FF001D8B) at 100% health". The Imp was 427 units away and had not been fighting Haiku. The rule takes the failures as a whole and any hostile within 450 units.

## Fix (harness)

- `_trapped_flight` lets the action through when the nearest foe is beyond `RETREAT_CLOSE` (400 units) and at full health: nothing shows it is what has been hurting you. A foe that is close, or already hurt, is still the fight to take.
- Test: `tests/test_play_care.py::test_running_is_refused_once_escapes_keep_failing_with_a_foe_near` (new cases at 427 units, unhurt and hurt).
