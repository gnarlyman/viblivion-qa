# AI-694: Led into the wall of the Arcane University

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_47`

Shara walked along the inner wall of the university and into it, three times, on her way to the Chironasium. She lost about five minutes, and then found the gate by choosing it as a goal.

**Cause:** the paths of the university are in two halves. They meet only at two iron gates, and the game's paths do not say so. The route went to the point of her half that is nearest to the goal, and straight on from there.

**Fix**, for every character: the search for ways between separate paths ([AI-685](../AI-685/README.md)) now covers towns and other walled places too, not only the planes of Oblivion. Cyrodiil and the Shivering Isles are left out, because they are too large for it.

**Open:** the gate shuts by itself after five seconds. Shara opened it as a step of its own, and it had shut again before she walked.

Test: `tests/test_play_crossings.py`.
