# AI-498: At the top of a stair, under the open sky

**Status: FIXED on 2026-12-24, seen live.**

## Seen

With both minotaurs dead, a stair comes down to the Element of Resolve. `life_01_047` walked under it three times (decisions 6, 19 and 39),
looked for a switch, and asked the guide about it. The arena counts as outdoors.

## Cause

Indoors a thing on another floor is reached by the paths. Outdoors only load doors were. The mapped path up that stair is there. With that
repaired, `element_lab_1` still ended below: outdoors a point of the path counts as passed once she is nearer to the next one, which is so
beside the stair, 360 under its top.

## Fix

- A fixed thing out of reach of her eye's height is another floor outdoors too: the paths lead there, or she is told how far above or below
  it is.
- A point is not passed if the climb from here to the next would be steeper than the mapped leg.

Live: `life_01_048` walked up and took the Element of Resolve, the last of the four (decisions 1 and 2). The replay `element_lab_2` had
shown the same in 38 steps.

`skills.py` (`out_of_height`, `waypoint_passed`). Tests: `tests/test_play_passage.py`.
