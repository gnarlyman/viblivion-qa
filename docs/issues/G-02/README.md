# ~~G-02 (`P0`): `SetGameSetting`/`GetINISetting` Pointer Truncation, `g_aucSavedBipObjects` `.bss` Overflow & `NiGetViewerString` `%p` Overflow~~

| Field | Value |
|---|---|
| **ID** | `G-02` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | 64-bit / x64 Pointer Truncation & Buffer Sizing |
| **Status** | **MERGED ON `main` (PR #22)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`SetGameSetting`/`GetINISetting` ptr trunc (`0xC0000005`), `g_aucSavedBipObjects` overflow (`0xC0000409`), `NiGetViewerString` `%p`

## Evidence & References

[PR #22](https://github.com/new-coke/viblivion/pull/22) (`d57478f`, `b11` `V#296`, `V#356`)

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**G-02 (`P0`): `SetGameSetting`/`GetINISetting` Pointer Truncation, `g_aucSavedBipObjects` `.bss` Overflow & `NiGetViewerString` `%p` Overflow**~~ — **MERGED ON `origin/main` (`d57478f`, Merged [PR #22](https://github.com/new-coke/viblivion/pull/22))** — *Game Issue (64-bit / x64 Modernization)*. Verified on `b11` (`V#296` `s_render_debug_cmds`: `rc=0`, `10/10` shots, `qa_end.ess` `df=0`; `V#356` `s_lockpick_sneak` `SetGameSetting fLockPickAutoBase 105`: `100.0%` state).
