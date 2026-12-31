# Every code change leaves a 200 MB catalog bundle behind

**Class:** Harness. `play/session.py` `_preflight_bundle`. Part of H-520 (disk growth).

`ai_sessions/_cache/preflight_bundle_v1_<hash of the code>.pkl` is written for each version of the play code and
never removed. On 2026-12-31 there were 93 of them, about 15 GB, all written since 01:41 that day.

**Fix:** loading a bundle marks its last use; after a new one is written only the 8 last used are kept. A bundle
that is missing is built again in about a minute.
