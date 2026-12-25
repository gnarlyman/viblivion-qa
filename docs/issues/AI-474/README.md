# AI-474: The journal names things and does not say whether she has them

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_059`, decisions 85 to 92 and 103 to 107. The journal says that Sheogorath wants a lesser soul gem, a head of lettuce and some
yarn. After each reading she asked for her pack, then for each thing by name: seven questions about the pack in all.

## Fix

A journal entry she reads now says which of the things it names are in the pack, and which are not.

Names are found as for errands (AI-466), here also without a capital. In all 2,338 journal texts of the game 23 such words count, and nearly
all of them mean the thing: Lettuce, Yarn, Skooma, Nightshade. The exception is Staff.

`errands.py`, `session.py`. Tests: `tests/test_play_errands.py`.
