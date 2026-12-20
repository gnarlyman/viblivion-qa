# AI-334: turning at a wolf overhead instead of striking it

- **Domain:** AI Play Issue (`AI-*`), combat (`skills.py` `attack`) and fight feedback (`session.py` `_watch_fight`).
- **Session:** Haiku `20261219_191454_6c7a`, build 323. Died at t66 (`stop_reason: dead`) on a slope west of Skingrad (cell `0x00005EB2`).

## What happened

- Timber Wolf `FF001C9E` (60 HP). HP 154 at t36, 0 at t66. The wolf ended at 14.5. Most of its damage came from Cold Touch (10 per cast); the sword did about 1.9 per swing (2 swings per attack).
- t41 (backpedal, seq 1147-1182): at seq 1170-1175 the wolf stood on a rock right over Haiku, 5-30 units across and 70-150 up, with the crosshair on it (`target` = the wolf). `attack` swings only when `lined_up`: bearing and pitch both within 25 degrees. Overhead, the bearing swung from step to step, so each step was a 10-frame turn with no swing while HP fell from 102.5 to 94.1.
- Every losing verdict said "Practice on weaker creatures: rats, mudcrabs, wolves" while the foe was a wolf.

## Fix (harness)

- `attack`: the crosshair on the foe (`_target_ref == ref`) within `ATTACK_CLOSE` (70 units xy) counts as lined up, in new games. The game's own pick is proof of aim.
- `_watch_fight`: the practice list leaves out the kind being fought.
- Tests: `tests/test_play_combat_magic.py::test_a_foe_overhead_under_the_crosshair_is_struck_without_turning` (sent `close_in` before the fix), `tests/test_play_retreat_chase.py::test_the_practice_list_leaves_out_the_creature_you_are_losing_to`.

## Open

- Retreats from the wolf ended `danger` four times (t42-t47) at about 11 HP each. Heal ended `unsafe` seven times with the wolf close. The AI-317 trapped refusal fired once (t52).

## Live check

- Haiku `20261219_193059_d1f9`, from the node outside the cave (`6c7a_t00248`): attack (backpedal) on the same Timber Wolf `FF001C9E` at t6 ended `killed`, HP 111 of 154. Before that it travelled on for five turns (t1-t5) while the wolf bit, 154 to 111.
