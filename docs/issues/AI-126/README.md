# AI-126 · Near-rank advice persisted without the supplies to act on it

_Formerly H-320._

**Harness / QA Runner · fixed locally** in `opportunities`, `practice`, `progress` and `session`. Build 135, `field_training`.

Through decision 373 of `L5_terra_39`, 261 observations advertised a partial Alchemy rank. No usable recipe was required to trigger it. Percentage alone no longer prompts Alchemy. Other identical percentages appear up to twice per 48 recorded decisions. The complete progress estimate stays available by query.

After 48 decisions with unchanged saved ranks the development review can show repeated lookups, travel timeouts, short waits and net gold observed during the window. It expires after five decisions and resets on incomplete evidence or rank changes. It never declares a quest failed, picks an activity or spends gold. Replaying the records would have flagged four Alchemy lookups with zero net income at decision 59 and twelve short waits at decision 155. `L5_terra_40` at decision 124 instead had +52 gold despite repeated searches.

`tests/test_play_opportunities.py` and `tests/test_play_development_review.py` cover real leads versus percentages, changed and unavailable evidence, cadence and quiet windows. This finding concerns the driver's text observations.
