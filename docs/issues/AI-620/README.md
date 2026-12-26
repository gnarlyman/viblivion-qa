# AI-620: She never got out of a hollow beside a walkway

**AI Play** · fixed, seen in the game in `rt_climb_01` · seen in `rt_shara_20`, turns 1294 to 4735

Shara slid off a walkway and stood below it for ten minutes. Every walk ended stuck, and she asked for the next one. The land rises to 78 units under the walkway. That is within a jump: of 135 recorded ones the best rose 96. But the walk steps back before it jumps, and the step back took her down the slope.

**Fix, two parts:**

- `play/climb.py`: where a walk is stuck and a path runs 30 to 110 units above her, she goes to the highest ground at its foot, turns to it, and jumps with a short run. Four tries, two of them from a step to the side.
- `play/strand.py`: when no path ran beside her for three minutes and eight walks failed, the session ends as stalled, and the life goes on from a save made before that. On the recordings of eight runs this happens three times, and each time she really was stuck.

In `rt_climb_01`, started from the save in the hollow, the first jump took her from 588 to 667 and onto the walkway.

Tests: `tests/test_play_climb.py`.
