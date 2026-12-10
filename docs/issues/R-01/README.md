# ~~R-01 (`P0-1`): `0xC0000005` Broadphase `removeDuplicates` 64-Bit Handle Truncation (`Issue #12`, `s_save_load_menus`, `s_broadphase_transition_crash`)~~

| Field | Value |
|---|---|
| **ID** | `R-01` |
| **Domain** | ~~Non-Issue / Resolved~~ |
| **Category / Title** | - |
| **Status** | **FIXED / NON-ISSUE** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**R-01 (`P0-1`): `0xC0000005` Broadphase `removeDuplicates` 64-Bit Handle Truncation (`Issue #12`, `s_save_load_menus`, `s_broadphase_transition_crash`)**~~ — **FIXED ON `origin/main` (`4b04c95`, Merged [PR #21](https://github.com/new-coke/viblivion/pull/21))** — *Game Issue (64-bit / Havok)*. Verified in [Session `85ae6bb9`](conversation://85ae6bb9-10cd-48cb-a546-1ee316097b09) (`6/6` clean `s_save_load_menus` `#167..#172` on `main-7c96ed5`), in current sweep (`s_save_load_menus` `V#284`: `rc=0`, `12/12` shots, `qa_end.ess` saved; `s_broadphase_transition_crash` `V#267`: `rc=0`, `6/6` shots, `qa_end.ess` saved), and via `s_broadphase_transition_crash` A/B regression (`build_id = 4` `rc=3221225477` at `coc ICImperialLegionHQExit01` vs `build_id = 7` `run_166` `rc=0`, `95.28%` / `89.65%`).
