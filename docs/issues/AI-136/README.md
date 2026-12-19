# AI-136 · The persuasion score hid whether choices were working

_Formerly H-330._

**Harness / QA Shim and Runner · fixed locally** on build 135. [AI-131](../AI-131/README.md) made the wheel clickable. In `L5_terra_45` Terra finished Orok's round, 25 to 27. With Chanel, a 33 starting score rose to 52 then fell to 24, 26 and 22. The old driver could only see the score and remaining choices.

A separate QA DLL reads the four active wedges only when the game reports the playing state, matching visible menu and center, valid reaction and action enums, valid sizes, unique positions and a clickable target. The clean driver cross-checks the visible score, action positions and selected dimmers. Invalid evidence or an older build still permits ordinary clicks. The driver chooses each wedge. [Before a round](offer.png), the menu describes free play, the possibility of a loss and the paid alternative. At the end it can report the net change for the same speaker. Branch learning requires Speechcraft progress in two earned saves. Disposition alone gives no skill credit.

All assisted diagnostics used `L5_terra_40_t02751`. `QA_L5_wheel_02` [opened at 45](start.png), then [Joke changed the score](mismatch.png) and the first implementation rejected the telemetry. `_03` was stopped waiting for capacity, see [AI-135](../AI-135/README.md). `_04` isolated the mismatch. The second round's baseline stayed 43 while the visible score went to 38, 40 and 48. The fixed reader keeps the two values separate.

`QA_L5_wheel_05` used isolated `play_wheel2` (`ae60789c789d`) and the same start. The choices were Boast, Coerce, Joke and Admire. The screen and observation agreed at [50](boast.png), 49, 51 and [47 with Done enabled](done.png). Gold remained 73. Offline replay of all four transitions with the final feedback code returned only one summary, 45 to 47, net +2. No diagnosis used model calls. Sandboxes were removed. Tests in `test_play_persuasion_symbols.py`, `test_play_persuasion.py` and `test_play_practice.py` cover telemetry admission, incomplete and stale readings, changed speaker, clicks and absence of a rank.
