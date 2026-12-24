# AI-412: Sparring refused because people were near, and she looked for a quiet place by hand

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_025`, decisions 109 to 116, outside the gate of Chorrol. She asked to `spar`, to train Block on a Skeleton she summons
([AI-396](../AI-396/README.md)). The answer was `people_near`: a guard stood 411 units away. She went back to the path and pressed forward
for three seconds, five times. Then she looked into a food bag and did not come back to the training.

## Cause

`spar` needs 2,500 units without people, so that no guard joins in. It said so, and left the search to her. She does not see how far
that is, or where the nearest such place would be.

## Fix

- In the open country `spar` finds the nearest place on a path that is 3,000 units from everyone she sees, up to 8,000 units of walking,
  goes there and trains, all in one action. If people come along, it moves on, three times at most.
- It is offered among the things to do now when there is such a place.
- In a town, a house or a cave it still answers `people_near`.

`_apart` and `_walk_apart` in `src/vibqa/play/partner.py`, `nearest_where` in `src/vibqa/play/navguide.py`.

## Checked

- With the recorded people outside Chorrol it names a place 3,934 units off, 4,373 units to walk.
- `tests/test_play_partner.py`: a guard near, people all along the road, a town.
