# AI-719: She let go in the middle of the jump and slid back down the bank

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in the game.

**Seen:** `rt_life_47`, turns 7964 to 8245, a lake shore near Bravil. A Nirnroot stands 235 above the water. The way up crosses about 40 units of ground too steep to stand on (51 degrees). Mazgra jumped at it a dozen times, slid back each time, and three walks ended "stuck", 100 seconds in all.

**Cause:** the jump held "forward" for as long as somebody needs who makes 5 units a frame. She made 2 to 3. In the air, 50 units above the bank and with 60 to go, the key was let go. The step also ended before she was down, and the height in the air counted as "climbed". In four sessions, 8 of 14 jumps ended in the air.

**Fix, for every character and both drivers:** after the jump she goes on toward the spot in short steps until she stands, and only then it is asked whether she is up there (`climb._land`). No assumed pace is needed.

**Tests:** `tests/test_play_climb.py`.
