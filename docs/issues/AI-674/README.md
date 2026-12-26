# AI-674: An enemy locked in behind a wall ended every walk past it

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

Beside the way out of Morimath a skeleton stands in a secret room behind a shut wall. Each time Mazgra walked past, the walk ended: "An enemy is coming". It could not come. The harness watches an enemy for two seconds before it calls it harmless, and these two seconds began again whenever it was out of sight for a moment.

**Fix**, for every character and both drivers:

- An enemy behind a gate that is known to be shut has no way to her, from the first moment.
- That an enemy has no way is remembered for a minute after it is out of sight.

Not yet seen in the game: she opened that wall later in the same run and killed the skeleton.

Tests: `tests/test_play_reach.py`.
