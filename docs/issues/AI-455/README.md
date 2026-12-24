# AI-455: Walks that failed with older code still counted

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_054`, decisions 1 to 10. The session began with the mended walk of AI-446. But the journal was shown with `failed_approaches:
4`, from the sessions before. So she aimed by hand, moved aside, and asked a stranger for work. Decision 11 was the walk, and it arrived in
four seconds.

## Cause

Failed walks are carried over from the sessions before, so that she does not run against the same wall after every restart. They say nothing
any more once the walk itself has changed.

## Fix

A session of a career notes which copy of the code it plays with. Failed walks count only from sessions with the same copy.

`checkpoints.code_id`, `Progress.remember_visit`. Test: `tests/test_play_clean_nodes.py`.
