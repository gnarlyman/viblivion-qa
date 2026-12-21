# AI-335: "a chapel's main altar" sent Haiku into Cadlew Chapel's ruin

- **Domain:** AI Play Issue (`AI-*`), driver guidance (`care.py` `DISEASE_CURE`).
- **Session:** Haiku `20261219_193059_d1f9`, build 323. Died at t52 (`stop_reason: dead`) in Cadlew Chapel (`0x000313B0`).

## What happened

- Haiku had Blood Lung. The disease hint said to pray "at a chapel's main altar". Its plan, carried from earlier sessions, was "Cure Blood lung at Cadlew Chapel main altar"; t0 surveyed "path to Cadlew Chapel".
- Cadlew Chapel is a ruin in the wilds held by foes. Haiku entered at t38 with 106 of 154 HP, surveyed "altar" and walked into a Necromancer and bandits (bases `0x0004B936`, `0x0004B938`, `0x000C8CA3`, `0x000C8BCF`). It killed one and died at t52.

## Fix (harness)

- `DISEASE_CURE` now says a town chapel's main altar, says the town chapels are inside the city walls, names the Great Chapel of Julianos (Skingrad) and the Great Chapel of Stendarr (Chorrol), and says a ruin in the wilds with Chapel in its name, like Cadlew Chapel, is a dungeon held by foes.
- Test: `tests/test_play_care.py::test_the_disease_cure_points_to_town_chapels_not_ruins_named_chapel`.

## Live check

- Haiku `20261219_195732_cc2f` (from `d1f9_t03695`): t6 noted "cure at town chapel main altar", t7 surveyed Chorrol and from t8 its goal was Chorrol's Great Chapel of Stendarr. It then stalled on the map ([AI-336](../AI-336/README.md)).
