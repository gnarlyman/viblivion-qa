# AI-660: 48 strikes that did not begin

**AI Play / Combat** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_shara_40`, build 377

A Clannfear had 3 health left. Its blow cut off Shara's own swing, and she staggered. After that 48 taps of the attack button in a row began no swing. Nothing else was tried, and she died.

In the game's code a new swing only begins once the arm has left the old one. After the cut-off blow it seems to hang there. Seen once in 1,150 finishing strikes of the last 400 fight logs. All others began within five ticks.

**Fix, for every character:** after six taps that begin nothing she puts the weapon away and draws it again, at most twice in a fight.

**Open:** whether the game itself is at fault (an arm that stays in a cut-off swing) or the original does the same. It has not been reproduced yet.

Tests: `tests/test_duel_chase.py`.
