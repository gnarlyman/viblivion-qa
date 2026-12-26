# AI-711: A walk that enemies broke off three times counted as done

**AI Play / Planning** · fixed in code and tests · found on 2026-12-26 in `rt_shara_53`

Shara was in the tower of the Oblivion gate outside Leyawiin. The plan said: take the Sigil Stone, then ask Count Caro for soldiers. After three fights on the way she set out for the count, and left that part of the tower.

**Cause:** a move that was done three times lately leaves the list for a while. The three walks that enemies had broken off counted as well. The step to the stone was hidden, and the one behind it moved up.

**Fix**, for every character that plays with `rt-play`: a step to a place counts only when she got there. After eight interruptions the step fails, as before.

**Open:** not yet seen in the game.

Test: `tests/test_rt_play_life.py`.
