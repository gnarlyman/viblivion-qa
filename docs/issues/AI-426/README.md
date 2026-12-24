# AI-426: She fell off the edge before a raised drawbridge three times

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_044` decision 20, `shara_after_045` decisions 16 and 24, Lifting the Vale. The way through Fangs of the Serpent (`0003887E`)
leads over a pit with a drawbridge (`00079676`). It was up. Each time she walked off the edge at `[582, -992]`, fell 400 units, lost up to
16 health, and took the long way round through another cave back to the same edge. The turn handle that lowers the bridge (`00079684`)
stands beside her way, some 430 units before the edge.

## Cause

The harness knows the bridge and its handle ([AI-382](../AI-382/README.md)), but it thought of a shut gate as a wall: she would find out by
walking against it, and then work the lever. In front of a raised bridge there is no wall.

A fall also puts its edge out of all later plans in that place. That is right for a cliff, and wrong for a bridge that has been lowered
since.

## Fix

- What has to be **lowered**, by its own script, counts as shut until she has used its handle, if a handle for it is known. In the game
  these are the drawbridge and one kind of stone steps.
- She waits ten seconds after the handle, because it takes two to work and the bridge needs time to come down.
- When it is down, the falls remembered beside it are forgotten.

`levers.known_shut`, `levers._opened`, `levers.pull`. Test: `tests/test_play_levers.py`.
