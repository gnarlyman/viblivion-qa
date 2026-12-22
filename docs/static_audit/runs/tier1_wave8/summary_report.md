# Tier-1 Wave 8 Full-Pipeline Audit (`Helium -> Neon -> Carbon`) — Summary Report

- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0` (source read strictly from `var/audit_tree`)
- **Playbook Version:** `v1.5` during execution (bumped to `v1.6` afterward with `FP-014..FP-016` discovered in Wave 8)
- **Scope:** Final **11 unscanned Tier-1 units** (`105` files, `2.76 MiB`) — completes **100% of Tier 0 + Tier 1** (`34/34` units, `217` files, `8.66 MiB`)
- **Funnel:** `146` Stage-1 leads -> `66` killed in Stage 2 (`7` merged) -> `73` Stage-2 packets -> Carbon Stage 3 (`68` `MINT_S_ISSUE`, `3` `REFUTED`, `2` `DORMANT_BY_CALLERS`) -> `7` cross-slice duplicates consolidated -> **`61` unique `S-152..S-212`**
- **Ripples Consumed (`ADDRESSED`):** `30`
- **Total Ripples in Queue:** `580`
- **New Dormant Records:** `26` (`24` Stage-2 `dormant_shunt` + `2` Stage-3 `DORMANT_BY_CALLERS`)

## Unit Outcomes

| Unit | Stage-1 Leads | Stage-2 Killed | Unique `S-*` Minted | Stage-3 Refuted | Minted IDs |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **`AU-1C-4-1`** | 12 | 5 | 5 | 0 | `S-152..S-157` |
| **`AU-1C-4-2`** | 0 | 0 | 1 | 0 | `S-155` |
| **`AU-1C-4-3`** | 30 | 12 | 10 | 2 | `S-158..S-168` |
| **`AU-1C-4-4`** | 0 | 0 | 1 | 0 | `S-159` |
| **`AU-1C-5-1`** | 15 | 8 | 3 | 1 | `S-169`, `S-170`, `S-171` |
| **`AU-1C-5-2`** | 15 | 6 | 10 | 0 | `S-172..S-181` |
| **`AU-1C-5-3`** | 15 | 4 | 9 | 0 | `S-182..S-195` |
| **`AU-1C-6-1`** | 29 | 16 | 8 | 0 | `S-190..S-198` |
| **`AU-1C-6-2`** | 0 | 0 | 1 | 0 | `S-199` |
| **`AU-1D-2-1`** | 15 | 7 | 6 | 0 | `S-200..S-205` |
| **`AU-1D-2-2`** | 15 | 8 | 7 | 0 | `S-206..S-212` |
| **Total** | **`146`** | **`66`** | **`61`** | **`3`** | **`S-152..S-212`** |

## Severity & PR Overlap Breakdown (`S-152..S-212`)

- **Severity:** `CRITICAL` = **21**, `HIGH` = **29**, `MEDIUM` = **11**
- **PR Relation:** `NONE` = **55**, `OVERLAPS_OPEN_PR(...)_STILL_PRESENT` = **6**, `COVERED_BY_OPEN_PR(...)` = **0**
- **Stage-3 Refuted (`3`):** `PKT-w81c4hpa-04` (`FP-014` `Actor::ShouldTalkTo` dominating guard), `PKT-w81c4hpb-01` (`FP-015` bilateral `PTYPE_DIALOGUE` teardown), `PKT-w81c5bl-01` (`FP-016` 0-caller dead virtual override `UpdateFollowers`).
- **Stage-3 `DORMANT_BY_CALLERS` (`2`):** `PKT-w81c5pl-02` (`UpdateMiddleLowList` copy-paste target), `PKT-w81c5pl-09` (`NullOutActorsPackage` ProcessLists[0..3] scan).
- **Consolidated Cross-Slice Duplicates (`7`):** `hpb-03 -> hpa-02`, `hpb-02 -> mh-01`, `hpb-04 -> mh-02`, `pl-03 -> c6b-01`, `bl-02 + hpb-05 -> mh-04`, `bl-03 -> hpb-10`.

## Stage-4 Runtime Proof Results (Wave 8 — `VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `origin/main` @ `81c0ecd`)

| `S-*` | Unit | Result | Run(s) | Guard Heap | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **`S-200`** | `AU-1D-2-1` | **CONFIRMED -> `G-191`** (`CRITICAL`) | `15`, `vib_run_17` | `1` | `0xC0000409` (`params=['0x2']`, `gs_report.c:220`, stack `Commands_Console.cpp:46`, `5112.dmp`) on `PrintToConsole "%20000.0f" 1` |
| **`S-208`** | `AU-1D-2-2` | **CONFIRMED -> `G-192`** (`HIGH`) | `16`, `vib_run_18` | `1` | `0xC0000409` (`params=['0x5']` `FAST_FAIL_INVALID_ARG`, `invalid_parameter.cpp:237` <- `IDebugLog.cpp:131` <- `Utilities.cpp:528`, `22808.dmp`) on `eval "a" % 2` |
| **`S-207`** | `AU-1D-2-2` | **CONFIRMED -> `G-193`** (`HIGH`) | `vib_run_19` | `1` | `0xC0000409` (`params=['0x7']` `FAST_FAIL_FATAL_APP_EXIT`, `abort.cpp:77` <- `ScriptTokens.cpp:258`, `8860.dmp`) on `eval (ar_List "abc")[0][10]` |
| **`S-210`** | `AU-1D-2-2` | **CONFIRMED -> `G-194`** (`MEDIUM`) | `vib_run_20` | `1` | `0xC0000095` (`EXCEPTION_INT_OVERFLOW`, `rva+0x4b142c [ScriptUtils.cpp:317]`, `27320.dmp`) on `eval (0 - (2 ^ 63)) % -1` |
| **`S-156`** | `AU-1C-4-1` | `OPEN_REPRO_DEFERRED` | `22`, `vib_run_25` | `1` | `vib_run_22` `@spawn` error; `vib_run_25` `startcombat player` + `sdt 6` + `tdt` exited `0` (600 frames) |
| **`S-160`** | `AU-1C-4-3` | `OPEN_REPRO_DEFERRED` | `24`, `26`, `vib_run_28` | `1` | `vib_run_24` `@spawn` error; `vib_run_26` `:Interface` missing & `SayTo` non-actor rejected; `vib_run_28` `:GamePlay=1` `Say HELLO 1` exited `0` (601 frames) |
| **`S-183`** | `AU-1C-5-3` | `OPEN_REPRO_DEFERRED` | `vib_run_23` | `1` | Console compiler rejected literal `6` (`must be a numeric value from 0-5`); requires `.esp` `SCTD` |
| **`S-191`** | `AU-1C-6-1` | `OPEN_REPRO_DEFERRED` | `21`, `vib_run_27` | `1` | `vib_run_21` `coc ChorrolWorld` failed; `vib_run_27` `iHavokSkipFrameCountTEST=1` exited `0` (840 frames) |

- **Wave 8 Stage-4 Precision:** **`4 / 4 = 100.0%`** decisive confirmed crashes (`4` deferred, `0` refuted). Note `G-190` is CLOSED for `H-511`, so promotions started at `G-191`.
- **Cumulative Stage-4 Precision (Waves 1–8):** **`28 / 29 = 96.6%`** confirmed hits (`67` open `G-*`, `183` active `S-*`).

