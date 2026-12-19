# AI-312: DeepSeek's session ended after three fast_travel replies sent from the game

- **Domain:** AI Play Issue (`AI-*`), play harness (`src/vibqa/play/session.py`).
- **Session:** DeepSeek v15dp, `20261219_133921_11df`, build 323, goal `kvatch_gear`. Ended `driver_invalid` at model turn 388.

## What happened

- Leaving the Chorrol Fighters Guild for a contract in Skingrad, DeepSeek answered with a malformed reply (raw tool-call markup), then twice `{"type":"fast_travel","name":"Skingrad"}` while in plain gameplay. Each was refused with the AI-286 message ("works only on the open map. Send press map now"), and three invalid replies in a row end the session.

## Fix (harness)

- `PlaySession._map_first`: a `fast_travel` reply in plain gameplay (mode `game`, no menu) becomes `press map`. The model then sees the open map and sends `fast_travel` there. Other menus still get the error.

## Verification

- `tests/test_play_care.py::test_fast_travel_from_the_game_opens_the_map_first`. Live check passed: DeepSeek v15dq (`20261219_140648_28fc`) t134 replied `fast_travel` from gameplay; the harness pressed map, and at t136 it fast-travelled to Fallen Rock Cave.
