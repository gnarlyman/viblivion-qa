# AI-596: For five sessions she was told that Henantier had all her things

**AI Play** · fixed · seen in `rt_life_05` to `rt_life_09`

In the dream of "Through a Nightmare, Darkly" she carried 24 things. When she woke they were gone, and her own 125 were back, all with one line of the conversation. The harness saw everything vanish while she talked to Henantier and noted that he had robbed her. From then on the models read "Henantier has all your things: your weapons, armor, potions and gold. Find them." It was in 21 of 76 calls of `rt_life_08`.

It would also have sent her back to `rt_life_06` after the death in the shrine, to a save from before that "robbery".

**Fix**

- Whoever has more things after the conversation than before was not robbed.
- An old note goes away once she owns twice as many kinds of things as were taken.
- After a death, only a save where the same person has her gear is left out.

Tests: `tests/test_play_keeper.py` (the last two), `tests/test_play_career.py`.
