# H-450: Scenario index test fails on `s_tree_canopy_shadow_reset`

**Classification:** Harness / QA Runner & Scripts / scenarios.
**Status** — **Fixed** in [QA #31](https://github.com/gnarlyman/viblivion-qa/pull/31) (`8ffc07d`). The canopy reset scenario explicitly disables the end save. The scenario is listed in `disable_end_save_scenarios` in [save_checkpoints.json](../../../scenarios/save_checkpoints.json). The index test passed on 2026-12-20.

`tests/test_weather_sync.py::test_scenarios_index_checkpoints_quest_stages_fix_and_draft_scenarios` previously failed.

```
AssertionError: Missing qa_end for s_tree_canopy_shadow_reset
```

Found on 2026-12-18 while testing [AI-253](../AI-253/README.md). The checkpoint failure was independent of the AI change.
