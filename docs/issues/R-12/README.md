# ~~R-12 (`P2`): `QUST 0x000135ED` (`SE07B` *"Ritual of Mania"*, `SCPT 0x0001656B`) Script-Local & Patrol Guard Delta~~

| Field | Value |
|---|---|
| **ID** | `R-12` |
| **Domain** | ~~Non-Issue / Timing~~ |
| **Category / Title** | Comparator (`QUST 0x000135ED` `SE07B` *"Ritual of Mania"*, `SCPT 0x0001656B`) |
| **Status** | **CLASSIFIED NON-ISSUE / RESOLVED IN `ess_diff.py`** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Background `UpdateLowList` patrol timer phase (`Guard01Go..Guard02Go` vars `31..32`, `Silo01Go..Silo04Go` vars `33..36` + `LowProcess` patrol guards) under `0x08000000` unstarted quest; fixed via scoped var-index exemption

## Evidence & References

[ess_diff.py:72-88,664-739](../../../src/vibqa/compare/ess_diff.py#L664-L739), [test_ess_diff.py:1315-1396](../../../tests/test_ess_diff.py#L1315-L1396)

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**R-12 (`P2`): `QUST 0x000135ED` (`SE07B` *"Ritual of Mania"*, `SCPT 0x0001656B`) Script-Local & Patrol Guard Delta**~~ — **CLASSIFIED NON-ISSUE / HARNESS TIMING ARTIFACT — RESOLVED IN [ess_diff.py](../../../src/vibqa/compare/ess_diff.py)** — Unstarted `QUST 0x000135ED` (`SE07B`, script `SCPT 0x0001656B`, flags `CHANGE_QUEST_SCRIPT_ONLY 0x08000000`) runs background `UpdateLowList` patrol timers `Guard01Go..Guard02Go` (script local vars `31..32` in `0..5`) and `Silo01Go..Silo04Go` (vars `33..36` in `0..1`) alongside `LowProcess` (`proc_level == 3`) patrol guards (`SE07B_PATROL_ACTOR_IDS`: `0x00056032`, `0x0007B14A`, `0x0007B3AA..0x0007B3AD`). Minor tick-phase differences between Retail and `--shim` produced spurious `1`-quest diffs (e.g. `s_walk` `V#476`). Resolved via scoped variable-index + `LowProcess` guard exemption (`ess_se07b_patrol_phase`) in [ess_diff.py:72-88,162-171,664-739,1965-1978,2767-2777](../../../src/vibqa/compare/ess_diff.py#L664-L739) and verified by [test_ess_diff.py:1315-1396](../../../tests/test_ess_diff.py#L1315-L1396) (any non-patrol var, out-of-range float, `has_sed`, or quest flag difference still fails strictly).
