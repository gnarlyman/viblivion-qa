# ~~G-03 (`P0`): `0xC0000374` Heap Corruption on Teardown (`PlayerCharacter::Update` / `Actor::IsFleeing` Static Package Double-Free)~~

| Field | Value |
|---|---|
| **ID** | `G-03` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | AI / Static Package Ownership |
| **Status** | **MERGED ON `main` (PR #23)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Double-free of static ESM `TESPackage` in `PlayerCharacter::Update` / `Actor::IsFleeing` (`0xC0000374` on exit)

## Evidence & References

[PR #23](https://github.com/new-coke/viblivion/pull/23) (`82aadbe`, `b13` `V#462` `99.98%` state)

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**G-03 (`P0`): `0xC0000374` Heap Corruption on Teardown (`PlayerCharacter::Update` / `Actor::IsFleeing` Static Package Double-Free)**~~ — **MERGED ON `origin/main` (`82aadbe`, Merged [PR #23](https://github.com/new-coke/viblivion/pull/23))** — *Game Issue (AI / `TESPackage` Ownership)*. Verified on `b11` (`V#297` `s_actor_script_cmds`: `rc=0`, `9/9` shots, `qa_end.ess` `df=0`).
