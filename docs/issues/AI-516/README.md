# AI-516: the Gatekeeper could not be found

**AI Play / Search** · fixed in `src/vibqa/play/world.py`, `src/vibqa/play/whereabouts.py`

## What happened

`life_01_050` had the arrows, the companion and the quest step for the Gatekeeper of the Shivering Isles. For 47 decisions (78 to
124) it went to and fro between the "Gatekeeper Skeleton", a gate and surveys. The search for "Gatekeeper" knew the skeleton, a
book, a gate and five copies in test cells.

## Cause

He stands before his gate eight times, once for each range of levels, all switched off. The quest switches one on. Such people are
looked up in the last save since AI-383, creatures were not.

## Fix

Creatures that start switched off are looked up in the save too. 559 people and creatures of the game are switched off at the
start.

## Checked

With the save `life_01_050_t01980` the first answer is the living Gatekeeper at the gate, 18,000 units east of the skeleton.
`life_01_050` itself met him at decision 125, on its way to its companion.

Tests: `tests/test_play_world.py`, `tests/test_play_whereabouts.py`.
