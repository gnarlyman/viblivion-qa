# AI-677: To and fro between two locked gates

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

Taking the Great Welkynd Stone locks two gates in Morimath. Both are "Very Hard", no key fits, and with Security 30 a lockpick has one chance in 169. The way out leads elsewhere ([AI-675](../AI-675/README.md)).

Each walk to the exit ran into the nearer gate, tried jumps and steps aside, and then went to the other one. The next walk began the same way, because a walk only kept clear of a gate when a way round it was known. Mazgra spent about five of 38 minutes on this.

**Fix**, for every character and both drivers:

- A door inside a place that she finds locked, that no key of hers opens and that is not worth her lockpicks, counts as a wall. Routes, doors and enemies behind it are treated as behind any other shut gate ([AI-661](../AI-661/README.md)): the way out is planned round it at once, and when there is none she is told what is in the way.
- It is a way again when she gets the key, or enough skill and lockpicks, when a quest moves on, or after some hours. The game itself may have opened it.
- Saved with the character, so the next session knows it too.
- She learns that a gate is open by walking through it from end to end. Three flights of steps rise out of the pit there, and what lies above counted as out of reach.

**Checked** on the game's path data: with both gates seen, the way out of Morimath leads through the door behind the King's chamber.

Not yet seen in the game.

Tests: `tests/test_play_gates.py`.
