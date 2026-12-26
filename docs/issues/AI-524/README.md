# AI-524: `rt-play` opened and closed the journal over and over

**AI Play / rt-play intents** · fixed, checked in the game

In `rt_20261225_162700_dfdb06`, 163 of the first 167 decisions opened the journal or closed it again. Each menu should be offered once per
session. An open journal was counted as `menu_1`, but the check looked for `map`.

Fixed: a menu is counted under its own tag when its key is pressed. In `rt_20261225_163017_d47805` (same save, 1 minute) the journal was
opened once, and she walked about 11,000 units through two cells. Test: `test_each_menu_is_offered_once_per_session`.
