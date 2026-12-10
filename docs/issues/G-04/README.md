# ~~G-04 (`P2`): Persuasion Wheel Mouse & Controller Selection (`PersuasionMenu`)~~

| Field | Value |
|---|---|
| **ID** | `G-04` |
| **Domain** | ~~Game Issue~~ |
| **Category / Title** | UI / Input (`PersuasionMenu`) |
| **Status** | **MERGED UPSTREAM (`78d0c08` PR #24, `b11`/`b18`/`b28` Verified)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Persuasion wheel stuck open with `Done` disabled on `b13`/`b16`; fixed when stacked with PR #34 on `b18` (`V#813` `97.74%` save) & `b28` (`V#987` `75.71%` Head / `82.64%` State); merged upstream at `78d0c08`

## Evidence & References

[PR #24](https://github.com/new-coke/viblivion/pull/24) (`78d0c08`) / `b28` `V#987`

## Detailed Notes (Section A — Open Game Issues (Open Upstream PRs Tested on `new-coke/viblivion` — NOT Merged on `main`))

### G-04 (`P2`): Persuasion Wheel Mouse & Controller Selection (`PersuasionMenu`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *UI / Input (`PersuasionMenu`)*
- **Status:** **MERGED UPSTREAM ON `main` (`78d0c08` at `2026-12-06T23:03Z`) — Verified Stacked on `b18` & `b28`** ([PR #24](https://github.com/new-coke/viblivion/pull/24), branch `bugfix/persuasion_wheel_fix`; tested before upstream merge on `b18`, merged after `b16`/`b18` baseline, and included in local `b28`)
- **Architectural Coupling (`d4e549a`):** PR `#24` reverted its earlier `InterfaceManager::Idle` mouse/keyboard wheel workaround and `CursorQuadrant()` branches once PR `#34` fixed the root `NiCollision::NiPick` distance scaling bug (`G-22`), retaining `DoIdle()` cursor ray-picking + `DoClick` (`0`, `1`, `0x1A`) + `PAD_UI()` controller hover.
- **Evidence on `b11`, `b16`, and `b18` (`pr-stack-9-24-34-35`):** On `b16` (without `#24`/`#34`), `PersuasionMenu` stayed locked (`Done` disabled) in `s_triangle_pick_distance_scaling` (`V#738` `48.87%` / `0` saves), `s_dialogue_barter` (`V#721` `39.82%` head, `0` saves), and `s_wave3_persuasion_alchemy_crafting` (`V#759` `50.48%` head, `0` saves). On **`b18` (open PR `#24` + `#34`)**: `s_triangle_pick_distance_scaling` (`V#813`) clicks all 4 wedges, enables `Done` ([V#813 vib_f04998.png](<artifacts_root>/artifacts/vib_run_813/vib_f04998.png)), returns cleanly to world, and writes `qa_end.ess` (**`97.74%` Save**); `s_dialogue_barter` (`V#796`) completes all 4 wedges cleanly (`"We'll see."`, `Done` enabled at [V#796 vib_f02412.png](<artifacts_root>/artifacts/vib_run_796/vib_f02412.png), though an un-dismissed `Tutorial` modal + `H-21`-broken Retail `R#602` leave `0` saves); `s_wave3_persuasion_alchemy_crafting` (`V#829`) lands 1 wedge (`Coerce` lit green at [V#829 vib_f08453.png](<artifacts_root>/artifacts/vib_run_829/vib_f08453.png)) before rapid script clicks (~57–62f apart) drop during speech cooldown.
