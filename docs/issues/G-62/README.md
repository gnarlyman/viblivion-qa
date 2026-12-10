# G-62: Retail Allocates More Temporary FormIDs Than viblivion During Staff Hits (AI Off, Same Inputs)

| Field | Value |
|---|---|
| **ID** | `G-62` |
| **Domain** | Game Issue (candidate) / Magic / AI |
| **Category / Title** | Retail Allocates More Temporary FormIDs Than viblivion During Staff Hits (AI Off, Same Inputs) |
| **Status** | **OPEN (low) — now within Retail's own spread** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a7b0, `s_exotic_creatures_weapons` (pinned, AI off): both engines consume FF000905–908 up to the Discord/Submission stage. Then a Shock staff hit consumes 2 more IDs on Retail, and Pacification/Weakness/Thunderbolts 1 more. End `next_object_id`: Retail 0xff00091a / 0xff00091d (`R#3300`, `R#3310`, `R#3318`); viblivion 0xff000914 in every run (`V#3298`, `V#3299`, `V#3306`–`V#3309`, `V#3317`, `V#3325`). These are temporary refs not written to the save, so they were not identified. Next step: log created-form allocation (`CreateReferenceAtLocation` / `TESDataHandler` next-ID) during one staff hit on each engine. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** `next_object_id` Retail 0x91d vs viblivion 0x91c (was 0x914 on every earlier run); the two Retail goldens themselves give 0x91a and 0x91d. Close as noise after one more Retail capture.
