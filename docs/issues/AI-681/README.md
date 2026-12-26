# AI-681: Chose a save in the load menu and played on from there

**AI Play / Session** · fixed in code and tests · found on 2026-12-26 in `rt_life_29`

Martin was slain in the Battle for Bruma, and the game showed its load menu. The session clicked "load" there and played on. Such a reload is not allowed: a session after a lost game starts from a checkpoint. So the next save, `rt_life_29_t16010`, was refused as a start ("input from load menu during New Game session").

**Cause:** the session looked for the load menu, and for a death, only after an action. In `rt-play` the game goes on while a model thinks, so the menu came up between two actions.

**Fix**, for every character and both drivers: the session also looks before and after each choice, and ends there with `load_menu` or `dead`. `rt-play` then goes on by itself from an earlier save.

Test: `tests/test_play_new_game.py`.
