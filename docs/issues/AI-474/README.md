# AI-474: The journal names things and does not say whether she has them

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_059`, decisions 85 to 92 and 103 to 107. The journal says that Sheogorath wants a lesser soul gem, a head of lettuce and some
yarn. After each reading she asked for her pack, then for each thing by name: seven questions about the pack in all.

Decisions 109 to 116: in Best Goods and Guarantees at Leyawiin no errand was written down. The merchant told her of Rosentia Gallenus, and
the yarn was forgotten.

## Fix

A journal entry she reads now says which of the things it names are in the pack, and which are not.

Names are found as for errands (AI-466), here also without a capital. In all 2,338 journal texts of the game 23 such words count, and nearly
all of them mean the thing: Lettuce, Yarn, Skooma, Nightshade. The exception is Staff.

What the current entry of an open quest asks her to bring now counts like an errand, also when she wrote none down: it is bought, picked up
and kept, in the number the text gives. A merchant is searched for it only when the game data say they may have it. Tried on the same 2,338
texts, this finds nearly only true requests with the right numbers: 20 bear pelts, 6 cloves of garlic, 12 slaughterfish scales.

Live: `shara_after_060`, decision 20. The entry on Sheogorath came with "you carry: Lesser Soul Gem" and "not in your pack: Lettuce, Yarn".
She asked nothing more about the pack and looked for lettuce.

`errands.py`, `market.py`, `quest_log.py`, `session.py`. Tests: `tests/test_play_errands.py`.
