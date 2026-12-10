# ~~I-02 (`P1`): `LockpickMenu` Remaining Open After `Auto Attempt` (`s_lockpick_sneak`) (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-08`**)~~

| Field | Value |
|---|---|
| **ID** | `I-02` |
| **Domain** | ~~Needs Triage~~ -> **Harness / QA** |
| **Category / Title** | Deterministic Shim `GetTickCount()` RNG Seed |
| **Status** | **RECLASSIFIED -> `H-08` (RESOLVED)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`AutoAttempt` matches vanilla 71% odds; fixed with `SetGameSetting fLockPickAutoBase 105` -> `R#355`/`V#356` **`100.0%` state**

## Evidence & References

[Triage `9408bf55`](conversation://9408bf55-752c-4d35-8955-11d93dc79cb2) -> `H-08`

## Detailed Notes (Section C — Triage Results (`I-01`..`I-05`: All `0` Engine Bugs — Crossed Out as `viblivion` Non-Issues))

### ~~I-02 (`P1`): `LockpickMenu` Remaining Open After `Auto Attempt` (`s_lockpick_sneak`)~~ (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-08`**)
- **Domain & PR Overlap:** **Harness / QA Issue** — *Deterministic `--shim` `GetTickCount()` RNG Seed & Non-Idempotent Scenario*. Confirmed persistent on `build_id = 11` (`V#313`: `58.77%` head, `40.0%` state); NOT affected by PRs `#9, #22..#25`.
- **Root Cause (`file:line`):** [LockPickMenu::AutoAttempt](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Interface/LockPickMenu.cpp#L680-L703) matches vanilla `0x005B0260` ([cluster_005afd50.cpp:236-247](<local_artifact>)): at Security 100 on Very Easy (`1` tumbler), `GamePlayFormulas::GetLockPickAutoAttemptOdds` ([GamePlayFormulas.cpp:2488-2493](https://github.com/new-coke/viblivion/blob/main/src/TESShared/GamePlayFormulas.cpp#L2488-L2493)) yields `71.00%` (a legitimate `29%` fail chance) seeded via `Random(appTimer.GetTime())`. Stripping ~1,197 Retail console frames places Viblivion's click at `frame = 733` (`12,216 ms`), where MSVC LCG rolls `71.62 >= 71.00` every run, legitimately breaking 1 pick (`Picks Left: 25 -> 24`, [vib_f01911.png](<artifacts_root>/artifacts/vib_run_255/vib_f01911.png) -> [vib_f02085.png](<artifacts_root>/artifacts/vib_run_255/vib_f02085.png)).
- **Visual Evidence:** [V#255 vib_f02085.png](<artifacts_root>/artifacts/vib_run_255/vib_f02085.png), [V#313 vib_f02085.png](<artifacts_root>/artifacts/vib_run_313/vib_f02085.png) vs [R#50 retail_f02085.png](<artifacts_root>/golden/s_lockpick_sneak/run_50/retail_f02085.png).
