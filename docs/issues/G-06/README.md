# ~~G-06 (`P1`): `Script::SetTargetRefractionFire` Null `apRefObject` Dereference (`0xC0000005`)~~

| Field | Value |
|---|---|
| **ID** | `G-06` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | Vanilla Engine Crash (`0x00507FF0`) / Console Dispatch |
| **Status** | **MERGED ON `main` (PR #26)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`Script::SetTargetRefractionFire` null `apRefObject` guard (`if (pRef && !dynamic_cast<Actor*>(pRef))`, `+1/-1`)

## Evidence & References

[PR #26](https://github.com/new-coke/viblivion/pull/26) (`ec81cff`, `V#317` `98.67%` state)

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**G-06 (`P1`): `Script::SetTargetRefractionFire` Null `apRefObject` Dereference (`0xC0000005`)**~~ — **MERGED ON `origin/main` (`ec81cff`, Merged [PR #26](https://github.com/new-coke/viblivion/pull/26))** — *Game Issue (Vanilla Engine Crash `0x00507FF0`)*. Verified live (`V#317`: `rc=0`, `9/9` shots, `qa_end.ess`, `98.67%` state) before upstream merge.
