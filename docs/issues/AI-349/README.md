# AI-349: A foe that regenerates as fast as it is hurt was fought to the death

**Classification:** AI Play Issue / fight odds and the trapped rule (`src/vibqa/play/session.py`).
**Status:** Harness fix in place; live check pending.

## Evidence

Haiku `20261219_230557_e819` (build 323, goal `kvatch_gear`) died in Grayrock Cave to a Troll (`FF001E68`, base `00002DBC`, 80 HP).

- t67-t70: the trapped rule (AI-317) refused move, go_to and retreat with "Running is not working".
- t71: an `attack` ended `hp_low` after 4 swings. The player went 54 -> 9 HP. The Troll went 80 -> 76.9 after recovering 2.8 HP during the exchange.
- Magicka was 12.9 of 88, too little for Cold Touch, so the fight was sword-only.

At ~2.8 damage per swing against the Troll's regeneration, that fight could not be won, and the trapped rule kept the agent in it.

## Fix

- `PlaySession._regenerates`: after an attack of at least 3 swings (no casts) in which the foe recovered HP and lost at most 5% net, `fight_odds` gets `verdict: "hopeless"`. Its hint says to stop swinging and leave, then come back with fire, a spell with enough magicka, or a stronger weapon. The foe is recorded in `regenerating_foes`.
- `_trapped_flight` no longer refuses running when the nearest foe is in `regenerating_foes`.

Tests: `tests/test_play_retreat_chase.py` (`test_e819_troll_that_regenerates_between_swings_is_hopeless_and_running_is_allowed`, `test_a_foe_that_recovers_a_little_but_still_drops_is_not_hopeless`).