# H-143: A Pin 40 Frames After a Cross-Cell `player.moveto` Can Still Land Inside a Retail Load

| Field | Value |
|---|---|
| **ID** | `H-143` |
| **Domain** | Harness / Weather sync |
| **Category / Title** | A Pin 40 Frames After a Cross-Cell `player.moveto` Can Still Land Inside a Retail Load |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found during H-142. H-126 allows a pin 40 frames after a `moveto`, and the next-event rule trusts the script's timing. Of 50 measured `player.moveto` pins, 4 loaded a new cell and took 105–115 frames, longer than the 40-frame floor. Whether a `moveto` crosses cells can't be told from the script, and the injection must be identical on both engines, so it can't depend on the Retail golden. No confirmed golden has a pin inside a load today. Proposed: the viblivion runner checks the pin events against the Retail golden's `load_spans` and warns (`pin_in_retail_load`); alternatively the shim drops keyboard events whose script frame is inside a Retail load span (except the teleport's own Enter-up), mirroring Retail, at the cost of changing the H-21 burst behaviour.
