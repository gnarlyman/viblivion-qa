# H-450: Scenario index test fails on `s_tree_canopy_shadow_reset`

**Classification:** Harness / QA Runner & Scripts / scenarios.
**Status:** Open. It is part of the uncommitted scenario work on branch `codex/ai-timing-and-previews`.

`tests/test_weather_sync.py::test_scenarios_index_checkpoints_quest_stages_fix_and_draft_scenarios` fails:

```
AssertionError: Missing qa_end for s_tree_canopy_shadow_reset
```

Found on 2026-12-18 while running tests for [AI-253](../AI-253/README.md). It is unrelated to that change. The uncommitted `scenarios/index.json` adds about 2,600 lines. Either the scenario script needs a `qa_end` marker or its index entry is incomplete.
