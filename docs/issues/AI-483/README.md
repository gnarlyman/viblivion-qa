# AI-483: The next ground is not the one she walks to

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`onward_try_045` was stopped by an enemy on the way to a ground with Lady's Mantle (decision 13). Later it picked that ground from its edge,
and was told that the next one was 6,853 units away (15). Asked again (16), it walked to the first one, 2,797 units off, where nothing was
left, and named the other one again.

## Cause

The ground of a walk that was broken off is remembered. The sweep that picked it from where she stood did not take it off.

## Fix

Swept from within 3,000 units, a ground is done with. One that is farther away is still the next, and the answer names it.

`gather.py` (`_still_ahead`). Tests: `tests/test_play_gather.py`.
