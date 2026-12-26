# AI-760: Lines spoken around her did not reach the models

**Type:** AI Play / Senses. **Status:** fixed in code and tests. Found on 2026-12-26, after the question "can the agent hear dialogue outside of the conversation window?"

**Seen:** In `start_01_001`, 62 lines were spoken around Elara as subtitles. Many reached no model, among them "Wait here with the Emperor. Guard him with your life." and "Stick close and let us do our job…".

**Cause:** Only the lines of the last step were passed on. In `rt-play` most steps need no model, so what was said during them was gone by the time a model was asked.

**Fix, for every character and driver:**
- The session keeps the last 24 lines, without small talk and without repeats (`smalltalk.Overheard`).
- Every mode gets the lines of the last 60 seconds, six at most.
- In `rt-play` the planner gets what was said since its last plan, twelve lines at most. The decision model gets the lines of the last 20 seconds, three at most.

**Tests:** `tests/test_play_smalltalk.py`, `tests/test_rt_play_life.py`.
