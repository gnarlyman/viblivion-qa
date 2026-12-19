# AI-123 · The driver could only read time by opening a menu

_Formerly H-317._

**Harness / QA Shim and Runner · fixed locally** in `TurnWriteObs` and `v3.model_observation_v3`. Build 135, `field_training`. The two diagnostic sessions were assisted, eight decisions each, zero model cost, clean exits. The default DLL was left in place. The separate DLL lives under `E:\ViblivionQA\shims\play_clock`.

`L5_terra_38` stalled waiting in an inn. The driver could check the time only via the menu. Raw observations lacked the hour even though the shim already sampled it. Report `game_clock` in 24-hour format only with a valid hour in a loaded game, outside menus and fades. `tests/test_play_clock.py` covers midnight, truncation and absent or invalid samples.

* `QA_L5_clock_01`, Market District, 27.4 s. The clock at 19:15 and [19:17](outdoor.png) matched the Wait menu.
* `QA_L5_clock_02`, The Merchants Inn, 23.5 s. [21:06 on day 3](before.png), then a four-hour Wait. After the fade and a little game time, the model observation read 01:07. [The next menu](after.png) confirmed the time and day 4.

A time of day suggests when to check for a person. Verify their actual presence and any journal change.
