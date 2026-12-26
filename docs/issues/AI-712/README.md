# AI-712: The last scene of the main quest counted as a stall

**AI Play / Harness** · fixed in code and tests · found on 2026-12-26 in `rt_life_45`

Mazgra brought Martin to the Dragonfires. While he fought Mehrunes Dagon, the session ended as stalled, and the next one began again inside the temple.

**Cause:** the game takes the controls away during that scene. The harness waits, three seconds at a time. After eleven equal waits the check for loops ended the session.

**Fix**, for every character: while the game holds the controls, waiting is no loop. After five minutes in one scene it counts as a fault, as before. The harness also waits up to three minutes, instead of one, before it asks a model.

Test: `tests/test_play_progress.py`.

**Seen in the game:** `rt_life_47` waited through the whole scene. Martin drove Dagon out, and Ocato named Mazgra Champion of Cyrodiil: the main quest is finished.
