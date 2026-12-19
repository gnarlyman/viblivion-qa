# AI-120 · A queued level hid its attribute projections

_Formerly H-314._

**Harness / QA Runner · fixed locally** in `advancement.attributes`. Build 135, `field_training`.

At `L5_terra_36_t01956` the single row held nine major gains. Restoration supplied the tenth. `t02244` had two rows, first empty, second [3,8,2,3,15,8,1,0]. Showing only the first row would discard all bonuses. Previously the driver had raw rows but no projection for this state.

Only for a ready, ten-advance save with two complete rows and an empty first row, report a capped estimate from the second row. Withhold a new training budget. The live menu and the next earned save establish the result. `tests/test_play_advancement.py` covers invalid or unverified shapes.

`L5_terra_39_t00088` reproduced the second row. [The menu](offer.png) offered +4 Intelligence, +5 Speed and +4 Endurance. `t00105` (`787a62a58886`) recorded those gains and only the empty row remained. [Earlier controls](../AI-110/README.md) used another distribution. Multiple banked levels remain unverified.
