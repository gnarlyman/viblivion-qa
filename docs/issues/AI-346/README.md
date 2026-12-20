# AI-346: "last stand" heals repeated until death beside a nearly dead bandit

- **Domain:** AI Play Issue (`AI-*`), action checks (`session._heal_spam`).
- **Session:** Haiku `20261219_215212_64cd`, build 323, Charcoal Cave. `stop_reason: dead` at model turn 119.

## What happened

- At t108 Haiku drank its Weak Potion of Sorcery for magicka (the AI-344 situation, handled this time).
- t110-t118: it cast heal seven times while a Bandit (`FF001DFD`, 15.6 of 73 HP, 21%) hurt it from 90-190 units away. Each heal past t110 was the "last stand" emergency ("One cast or potion only"), but nothing enforced "one". Some casts failed (magicka rose, HP fell), and HP went 15 → 0.
- A retreat at t116 was refused by AI-317's trapped rule. It never attacked the nearly dead bandit.

## Fix (harness)

- `PlaySession._heal_spam`: after two last-stand heals in a row with a hostile within 600 units, another `heal` or `retreat` is refused. The hint points at the weakest hostile nearby, with its ref and health %: attack it, or leave by a door.
- Test: `tests/test_play_retreat_chase.py::test_repeated_last_stand_heals_go_to_the_weakest_foe`.
