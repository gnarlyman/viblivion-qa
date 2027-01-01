# An enemy behind a locked door counts as a threat with every step to the side

**Domain:** AI play, fights and walks (`play/reach.py`). Found by incident 622.

## What happened
`vanilla_new_knight_051` (Mograsha) was 18 decisions in Moss Rock Cavern (cell `00014983`) without progress. Raelynn (`00185379`) and their zombies stood behind Wood Door `0005B911`: locked at 80, shut the whole time.

- They counted as "behind a gate" only while the straight line from Mograsha to them crossed the door. A step to the side and they were enemies again: both `loot` walks to the chest and the walk to the key ended "hostile_near", and three attacks ended "unreachable".
- `go_to` the door was refused: "That door needs a key you do not carry, and enemies are close". Those enemies were the ones behind it.

Mograsha left the cave without help and went on with another quest.

## Fix
`reach` asks the path map (`levers.locked_off`, which was there already) whether every way to the enemy leads through a door found locked. As soon as the door opens, the enemy counts again.

## Evidence
30 recent sessions of all six careers: 21 times an enemy was cut off like this. Within 900 frames no door opened, and none of them was hurt by the character. Test: `tests/test_play_gates.py`.

## Open
- At t820 Mograsha stood at the Necromancer's Chest (`0005B914`) that holds the key. A fight began before it was opened, and nothing led back to it.
- "needs a key" in the refusal is not true for a door with a Hard lock.
