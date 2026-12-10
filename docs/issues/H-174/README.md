# H-174: Retail Delivers Keys Pressed During a Load in a Burst 3–19 Frames Before the Load Ends

| Field | Value |
|---|---|
| **ID** | `H-174` |
| **Domain** | Harness / Retail Oracle (dinput stand-in) |
| **Category / Title** | Retail Delivers Keys Pressed During a Load in a Burst 3–19 Frames Before the Load Ends |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Retail's dinput stand-in queues input pressed during a load and delivers it in one burst 3–19 frames before gameplay resumes (3 frames in `s_console_world_cmds` and `s_water_swim_horse`). A key timed inside a load can therefore land in gameplay on Retail, while the shim maps it onto the load mark (H-21). Fix: deliver queued keys after the load on the same frame the shim does, or drop them (as H-142 avoided for weather pins).
