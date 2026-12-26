# AI-577: She went to fetch a crystal that was already in its place

**AI Play** · fixed in code and tests, not yet seen in the game · seen in `rt_life_03`

The first Focus Crystal of Xedilian was seated in its nexus, and the list of quest items still offered it.
Things whose script only shows a message when used (Active Focus Crystal, Ritual Torch, Dagger of Depletion) are no longer on that list. 279 quest items are left.

Tests: `tests/test_play_market.py`.
