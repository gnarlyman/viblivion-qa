# A switch above eye height is looked at once, from the way to it, and given up

**Domain:** AI play (walk to a thing, `skills._go_to`). Incident #645, `vanilla_new_evil_096`, Nornal (`0001664D`), 2027-01-01.

## What happened

Veyrala needs the Push Block `00053283` (-2087, -359, 106) to open Hidden door `00053282`, behind which the chest with Azura's key lies. `go_to` ended twice with `arrived_no_target`, "It is 126 units above you, out of reach from here", at (-2024, -233, -21). The picture `frames/t0849.webp` shows a pillar.

## Cause

- The block is 113 units above the floor. From 110 on, `interaction_approach` sets a spot to press it from: the nearest path point, (-1980, -320, -8).
- On the way there the block came within reach. The walk looked from where it stood and missed: the pillar was in between.
- "Goes round to its other side" was left out for everything with such a spot. So the walk ended there.
- The collision data shows that the spot itself lies behind the same pillar. The block can be seen from straight before it and from the south.

## Fix

After a look in vain, the walk goes round to the other side of a switch, a chest or an item that has such a spot too. Doors keep their own rule.

## Evidence

- `tests/test_play_walk_world.py::test_a_block_above_the_eye_is_looked_at_from_where_no_pillar_hides_it` (the real places): fails without the change, passes with it.

## Open

- Not seen live yet.
