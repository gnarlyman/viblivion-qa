# AI-451: Herbs and hammers picked up until she could not walk

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_035`. Three trips ended "stuck" because of what she had picked up on the way:

- Decision 272: she carried 259.55 of 260, took five plants, and had 260.05. She dropped a pearl.
- Decision 289: 259.95, and a repair hammer. She dropped a pair of boots.
- Decision 308: two more hammers. She dropped the club she trains with.

After the second and the third the next walk was refused as "same_blocked_route", though she could move again.

## Cause

Loot leaves 20 weight free. Plants and repair hammers were left out of that, because they weigh little: 0.1 and 1. A walk that did not get
on because of the weight was noted down as a blocked way.

## Fix

- With room for less than 1, no plant is picked and no hammer taken, neither on the way nor in a search. `gather` says `no_room`.
- A walk that ends because she carries too much says `over_encumbered` and what to do. It is not counted as a failed way.

`belongings.full`, `loot.wanted`, `wayside.plants`, `gather._sweep`, `skills._too_heavy`. Tests: `tests/test_play_gather.py`,
`tests/test_play_walk_world.py`.
