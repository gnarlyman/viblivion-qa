# AI-182 · Keep earlier campaign evidence auditable after a change of directions

_Formerly H-376._

**Harness / QA Comparator · fixed locally.** `L5_terra_102` ended after the goal text was updated for [self-directed work](../AI-181/README.md). Its original `work_review.json` reports that attempt identity did not match the goal. The old manifest hash also appears in earlier pilots.

The continuation audit now accepts the exact current definition or [the pinned earlier bytes](../../../src/vibqa/play/goals/history/field_training/17436834cb50c22185fea4393b5d3360ce02742e0d2af1be58f2c65d78a65847.json). Both must have the same judge contract, including watches, expected results and save requirements. Only directions and the optional self-directed setting may differ. No goal data supplied by an attempt is trusted. Missing revisions and altered bytes are rejected. Keep the historical file binary in Git to preserve its digest.

A read-only audit of `L5_terra_102` now accepts its identity and reproduces its failed verdict. This does not confer a pass, promote guidance or rewrite the original review. `test_play_goal_history.py` checks the pinned digest, changed contract, invalid identity, unsafe paths and absent archive. The earlier control for a bogus continuation digest still rejects it as an identity failure.
