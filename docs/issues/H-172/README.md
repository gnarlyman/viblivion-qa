# H-172: The End-Save Parser Gives No Position for Spawned (`FF…`) Actors

| Field | Value |
|---|---|
| **ID** | `H-172` |
| **Domain** | Harness / QA Comparator (`ess_diff.py`) |
| **Category / Title** | The End-Save Parser Gives No Position for Spawned (`FF…`) Actors |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`_parse_world_actor_or_refr` returns no position for created (`FF…`) actors, so spawned guards, archers and creatures can't be compared in end saves (seen in the G-54 knockback and wave2 checks). Fix: parse positions from the created-form REFR change records.
