# Pilot Unit A — Blind Recall Calibration Report

- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0`
- **Stage-1 Model:** `Gemini Helium (High)` (3 parallel `research` subagents, strictly blind — zero mention of `G-156`, `G-162`, fork PR `#41`/`#43`, or `ISSUE_TRACKER.md`)
- **Stage-0 Anchors:** `AU-1C-1a` (`4` raw-ptr anchors, `7` heuristics, `~75.7K` tok), `AU-1C-1b` (`0` anchors, `0` heuristics, `~84.6K` tok), `AU-1C-1c` (`4` raw-ptr anchors, `12` heuristics, `~78.6K` tok)

## Blind Recall Gate: **2 / 2 (100%) — PASSED**

| Holdout | Status | Caught By | Exact Citation |
| :--- | :--- | :--- | :--- |
| **`G-162`** (`ArrowProjectile::pShooter` dangling raw `Actor*` in `SaveGame`) | **CAUGHT** | Stage 0 (`RAW_FORM_PTR_FIELD`) + Helium High (`AU-1C-1a-L08`) | `ArrowProjectile.h:205`, `ArrowProjectile.cpp:760, 839, 1025, ...` |
| **`G-156`** (`Actor::Resurrect` unlink-before-scrub leaving `ExtraPackage::pPack` dangling) | **CAUGHT** | Helium High (`AU-1C-1b-L01` **and** `AU-1C-1a-L01`, even with 0 Stage-0 anchors in `AU-1C-1b`!) | `Actor.cpp:10558-10560` -> `LowProcess.cpp:3704-3709` -> `Package.cpp:342-343` -> `ProcessLists.cpp:800-855` |

## Stage-1 Raw Lead Counts & Calibration Holdout Exclusions

- **`AU-1C-1a`:** `15` raw leads (target `<= 15`) — `L01` (`G-156` holdout) and `L08` (`G-162` holdout) marked `CALIBRATION_HOLDOUT_VERIFIED`; **`13` net-new leads** sent to Stage 2.
- **`AU-1C-1b`:** `15` raw leads (target `<= 15`) — `L01` (`G-156` holdout) marked `CALIBRATION_HOLDOUT_VERIFIED`; **`14` net-new leads** sent to Stage 2.
- **`AU-1C-1c`:** `15` raw leads (target `<= 15`) — **`15` net-new leads** sent to Stage 2.
- **Total net-new leads routed to Stage 2 (`Gemini Neon (Medium)`):** **`42`** (3 clusters: `projectiles`, `extradata`, `effects`).

## Stage-0 Observations for Future Tuning
- `AU-1C-1b` (`ExtraDataList`) had `0` Stage-0 raw-ptr anchors because `Extra*` member fields are declared in `ExtraDataObjects.h` (now in `AU-1C-1d`). In future runs, pairing `ExtraDataList.{h,cpp}` with `ExtraDataObjects.h` as read-only header context will seed anchors deterministically too.
- `FP-001..FP-006` suppression worked cleanly (`10+` dead `#ifdef` blocks and `4–10` valid 2-phase swizzles suppressed per unit).

## Stage-2 -> Stage-3 Adjudication Summary (Pilot Unit A)

| Unit | Stage-1 Raw | Holdouts | Net-New | Killed S2 | Deferred S2 | Packets -> S3 | `MINT_S_ISSUE` | `DORMANT_S3` | `REFUTED_S3` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `AU-1C-1a` (`projectiles`) | 15 | 2 (`G-156`, `G-162`) | 13 | 2 | 4 | 6 | 5 (`S-6..S-10`) | 1 (`PKT-projectiles-06`) | 0 |
| `AU-1C-1b` (`extradata`) | 15 | 1 (`G-156`) | 14 | 3 | 5 | 6 | 6 (`S-1..S-5`, `S-15`) | 0 | 0 |
| `AU-1C-1c` (`effects`) | 15 | 0 | 15 | 2 | 7 | 6 | 4 (`S-11..S-14`) | 1 (`PKT-effects-01`) | 1 (`PKT-effects-02`) |
| **Total** | **45** | **3** | **42** | **7** | **16** | **18** | **15** | **2** | **1** |

- **PR Relation Breakdown across `S-1..S-15`:** `11` `NONE`, `3` `OVERLAPS_OPEN_PR(#N)_STILL_PRESENT` (`S-4` vs `#144`, `S-6` & `S-9` vs `fork#43`), `1` `COVERED_BY_OPEN_PR(#144)` (`S-15`).
- **Stage-3 `REFUTED`:** `PKT-effects-02` (`ProcessLists::ReferDestructorNullOut` `if (i < 2)` for `CheckDeletedCaster`) — refuted after 1-bounce slice proved `BaseProcess::GetActiveEffectList()` returns `0` on `LowProcess`/`MiddleLowProcess` and only `MiddleHighProcess`+ / `PlayerCharacter` own or serialize `pActiveEffectList`.

## Proposed Negative Filter Candidates (`FP-007+`, Pending Approval — NOT Yet Added to `PLAYBOOK.md`)

- **`FP-CANDIDATE-01` (from Stage-2 `effects` `L15`):** `ActiveEffect::Dispel(true)` only sets `bFinished`/`bDone` and calls `Finish()` without unlinking nodes from `ActiveEffectList`.
- **`FP-CANDIDATE-02` (from Stage-2 `projectiles` `L11`):** `TESSaveLoadGame::CreateBuffer(isize)` allocates a fixed non-reallocating per-form slab; caching `UInt16* pcount` across `SaveGameData`/`SaveNumericID` calls cannot dangle.
- **`FP-CANDIDATE-03` (from Stage-3 `PKT-effects-02`):** `ActiveEffectList` exists and serializes strictly on `MiddleHighProcess`+ and `PlayerCharacter`; `i < 2` scans in `ReferDestructorNullOut` / `CleanUpOtherMobileObjects` / `NonActorMagicCaster` are exact for `ActiveEffect` holders.
- **`FP-CANDIDATE-04` (from Stage-3 `PKT-effects-02`):** `TESForm::GetTemporary()` tests `FORM_Temporary` (`0x4000`, scratch/preview forms), NOT `0xFFxxxxxx` cell-temp/summoned/`PlaceAtMe` actors purged by `pcb` / `UnLoadAllTempData`.

## Stage-4 Runtime Proof Results (Wave 2 — Build `#355` `origin/main` @ `81c0ecd`)

| `S-*` | Unit | Result | Build / Run | Guard Heap | Exit / Dump | Exact Symbolized Site |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| **`S-14`** | `AU-1C-1c` | **CONFIRMED -> `G-166`** | `#355` / `vib_run_13793` | `0` | `0xC0000409` / `26268.dmp` | `gs_report.c:220` <- `MagicShaderHitEffect.cpp:290` |
| **`S-4`** | `AU-1C-1b` | **CONFIRMED -> `G-167`** | `#355` / `vib_run_13797` | `1` | `0xC0000005` / `22280.dmp` | `ExtraDataList.cpp:1147` (`TESSaveLoadGame.cpp:1030`) |
| **`S-4`** (PR `#144`) | `AU-1C-1b` | **STILL BROKEN** | `#349` / `vib_run_13799` | `1` | `0xC0000005` / `6104.dmp` | `ExtraDataList.cpp:1147` (`rva+0x881e9`) |
| **`S-3`** | `AU-1C-1b` | **CONFIRMED -> `G-168`** | `#355` / `vib_run_13800` | `0` | `0xC0000005` / `13628.dmp` | `ExtraDataList.cpp:1053` (null read `0x10`) |
| **`S-11`** | `AU-1C-1c` | **`REFUTED_AT_RUNTIME` (x64)** | `#355` / `vib_run_13792`, `13796` | `0` | `0` | `bhkUnaryAction.h:40` `operator*()` retains `this ?` on MSVC |
| **`S-2`** | `AU-1C-1b` | `OPEN_REPRO_DEFERRED` | `#355` / `vib_run_13795`, `13807` | `1` | `0` | Needs `.esp` scripted item initializing non-null `ScriptLocals*` |
| **`S-7`** | `AU-1C-1a` | `OPEN_REPRO_DEFERRED` | `#355` / `vib_run_13802`, `13809` | `0` | `0` | 3-attempt cap; needs confirmed live mid-flight projectile |
| **`S-12`** | `AU-1C-1c` | `OPEN_REPRO_DEFERRED` | `#355` / `vib_run_13803`, `13806` | `1` | `0` | `Activate player` defers delete; `coc` ticks ~29 frames before `pcb` |

- **Pilot Unit A Stage-3 -> Stage-4 Decisive Precision:** **`3 / 4 (75.0%)`** (`S-14`, `S-4`, `S-3` confirmed vs `S-11` refuted on Windows x64; Go/No-Go bar `>= 50%` **PASSED**). `3` additional candidates (`S-2`, `S-7`, `S-12`) remain `OPEN_REPRO_DEFERRED`.
- **Bonus Pilot Unit B (`AU-1D-1`) Smoke:** **`S-23` CONFIRMED -> `G-169`** (`vib_run_13808`, `#355`, `--guard-heap 0`, `0xC0000409` at `gs_report.c:220` <- `Commands_Script.cpp:206,211` <- `ExpressionEvaluator.cpp:749,273`).

### New Negative Filter Candidate (`FP-CANDIDATE-05`, Pending Promotion)
- **`FP-CANDIDATE-05`:** Before flagging a null-pointer member call on `bhkUnaryAction` (or similar wrapper classes), inspect the inline `operator*()` — `bhkUnaryAction::operator*()` (`bhkUnaryAction.h:40`) contains `this ? (hkUnaryAction*)phkObject : 0`, which MSVC retains on Windows x64 (preventing crash despite latent standard C++ null-`this` UB under Clang/GCC).
