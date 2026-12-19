# AI-253: Save-tree load records miss crashes before the first observation

_Formerly H-448._

**Classification:** Harness / QA Runner & Scripts / AI play save tree.
**Status:** Fixed locally 2026-12-18 (uncommitted). One part is still open.

## Problem

Found by the AI-play save audit (2026-12-18). In `PlaySession` startup (`src/vibqa/play/session.py`), `checkpoints.record_load` ran in the `finally` around `_first_obs_check`. `_launch()` and `_wait_obs(0, ...)` came before that `try`, so a crash or timeout before the first observation wrote no row to the node's `loads.jsonl`.

- **Example:** `_nodes/L5_terra_92_t02248/loads.jsonl` shows 2 of 2 loads OK. It has no row for the `L5_terra_100` crash ([G-137](../G-137/README.md)).
- **Scope:** across all 486 sessions started from a node, only `L5_terra_100` lacks a record because of this. `QA_L5_wheel_03` also lacks one, but it stopped while waiting for a slot, which is benign.

`first_check` was also set once outside the pre-roll retry loop, so a failed retry could have recorded an earlier attempt's `ok: true`. This never happened: no session combines `from_node` and `start_seed`.

## Fix

Each attempt now resets `first_check` and wraps `_launch`, `_wait_obs` and the first check together. When there is no first observation, the record is `{"ok": false, "obs_cell": null, "error": "no first observation"}`.

## Still open

A failed record keeps only `ok` and `obs_cell`. The saved cell, positions and distance exist only in the session's `result.json`.
