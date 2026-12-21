# AI-286: fast_travel sent outside the map ended a session as driver_invalid

**AI Play Issue / driver protocol.** Harness fix in place; live check pending.

## Problem

DeepSeek v15cj (`20261219_024822_c7a0`, turns 176-178) ended `driver_invalid` after three invalid replies in a row:

1. Malformed JSON: DeepSeek sent its own tool-call markup (`<｜｜DSML｜｜ calls>`) instead of a reply.
2. `{"type":"fast_travel","name":"Anvil"}` from the game, rejected with "Open the map and select the World map tab first".
3. The same `fast_travel` again, with the same rejection.

The message did not say how to open the map, so the model sent the same action again.

## Change

`validate_reply_v3` (`src/vibqa/play/v3.py`) now says: `fast_travel works only on the open map. Send {"type":"press","key":"map"} now, pick the World map tab, then send fast_travel`.

## Verification

`tests/test_play_v3.py::test_fast_travel_outside_the_map_says_how_to_open_it`. Live check pending.
