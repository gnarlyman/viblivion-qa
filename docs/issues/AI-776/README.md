# AI-776: Going through a door was reported as a fall through the floor

**Type:** AI Play / Situation model. **Status:** fixed in code and tests, not yet seen in a run. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found on 2026-12-26 in `batch1_good_009`.

**Seen:** The Tactics panel listed two problems: "Horizontal displacement speed 11310 u/s" and "Sudden vertical drop of 13900.1u". Elara had only gone from the open into a building.

**Cause:** The check leaves out a change of place. It compared with the view of the last decision. No decision had come of the first look inside, so the change of place was in a view that was never compared, and the next one was measured against the open country.

**Fix, for every character:** Each view is compared with the one right before it.

**Left:** Sessions that ran with the old code keep their false entries.

**Tests:** `tests/test_situation_v1.py`.
