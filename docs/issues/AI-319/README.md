# AI-319: melee could not reach a wolf pressed against the player

- **Domain:** AI Play Issue (`AI-*`), combat tooling (`src/vibqa/play/skills.py` `attack`, `session.py` fight odds).
- **Session:** Haiku `20261219_153810_0b3f`, build 323. Died to a Timber Wolf at model turn 48.

## What happened

- Three guarded attacks (model turns 31, 41, 44) made 1, 2 and 0 swings. The wolf stayed at 40% health (24.2 HP) throughout, while Haiku went from 99 HP to 10.
- Frame t0875 shows the sword out and the view pitched steeply at the ground, with the wolf above-left of the view.
- `attack` aimed at `wolf z + 20` and measured reach from the eyes (110 above the feet) to that point. The wolf sat 96-117 units away in xy, the closest its body allows. `hypot(108, 90) = 140.6`, which is just over the 140-unit reach. The loop kept stepping forward into the wolf and looking about 40 degrees down, and it rarely swung.
- Each result then said "You cannot win this fight ... Break off now", while the AI-317 trapped refusal said running had failed. Haiku alternated between the two until it died.

## Fix (harness)

- Reach is measured body to body: `hypot(xy, max(0, |feet dz| - 60))`. A fish while swimming keeps the eye-based measure.
- The aim point rises to a person's chest (+70) or a creature's middle (+35).
- On the same level (feet within 60), the view looks at most 30 degrees down.
- Guarded approach: the shield stays up (which also stops Run) only on the first look, while the foe closes, or within 1.4x reach. DeepSeek `20261219_155804_5538` (model turn 42) walked behind it for 30 steps while a Marauder kept about 200 units away. Test: `test_guarded_approach_runs_in_unshielded_while_a_foe_keeps_its_distance`.
- When `Progress.trapped()` holds, the losing-fight hint says to attack guarded, heal or drink a potion when the foe backs off, or take a nearby door to another area. It no longer says break off.
- Tests: `tests/test_play_combat_magic.py::test_a_wolf_pressed_against_you_is_within_reach` (it fails on the old code), plus the slope-touch test updated for the new reach.

## Status

Harness fix in place. Live, partly: in DeepSeek `5538` blows landed with the new reach (a Marauder went from 66 to 7 HP and then died), but it still died to two Marauders at Fort Strand.
