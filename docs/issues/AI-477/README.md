# AI-477: Gather leaves the ground it has just travelled to

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_060`, decision 29. Gather took the map to Water's Edge, where lettuce grows. There it answered that the next ground is near
Applewatch, 274,347 units away and too far to walk. `onward_try_043`, decision 94: the same at Garlas Agea with Aloe Vera. Four of the last
seven map trips of gather ended like that.

## Cause

After a map trip it looks once more for the nearest ground. That search leaves out everything within 3,000 units, because this is mostly the
ground she has just picked. Here it was the one she came for.

## Fix

It stays with the ground it came for unless another one is nearer. A ground within 1,500 units counts as reached, also when the walk to its
middle gets no closer.

`gather.py`. Tests: `tests/test_play_gather.py`.
