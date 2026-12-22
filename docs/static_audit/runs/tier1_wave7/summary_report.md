# Tier-1 Wave 7 Full-Pipeline Audit (`Helium -> Neon -> Carbon`) — Summary Report

> **Verification note, 2026-12-22** · All 14 runtime checks ran during the [H-511](../../../issues/H-511/README.md) game-data outage (`Shaders`, `Music`, `Video`, `LSData`, `Textures` missing). G-184 through G-189 stay confirmed: each crash is in plugin, save, script or text-buffer code that does not use those folders, and three stop on the predicted source line. Clean-install reruns are pending. The extra rendering crash is [closed as G-190](../../../issues/G-190/README.md). The static analysis is unaffected.

- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0` (source read strictly from `var/audit_tree`)
- **Playbook Version:** `v1.5` (bumped from `v1.4` to generalize `FP-011` for MSVC x64 non-virtual null-`this`-guarded / unused-`this` calls, citing `bhkWorld.h:487,490` and `NiTSimpleList.inl:74-83`)
- **Mode:** Full 3-stage pipeline (`Gemini Helium (High)` -> `Gemini Neon (High)` -> `Gemini Carbon (High)`) across 6 remaining Tier-1 units (`1.80 MB`, `10` files)
- **Stage-1 -> Stage-2 -> Stage-3 Funnel:** `90` leads -> `40` killed in Stage 2 -> `44` evidence packets -> `44/44` Carbon `MINT_S_ISSUE` (`PKT-w71c3b-01` consolidated into `PKT-w71c3a-02`) -> **`43` unique `S-109..S-151`**
- **Ripples Consumed (`ADDRESSED`):** `12` (`RIP-017, RIP-047, RIP-068, RIP-105, RIP-127, RIP-128, RIP-149, RIP-163, RIP-171, RIP-179, RIP-189, RIP-235`)
- **New Ripples Queued:** `176` (total `413`)
- **New Dormant Records:** `15` (Stage-2 `dormant_shunt`)

## Unit Outcomes

| Unit | Stage-1 Leads | Stage-2 Killed | Unique `S-*` Minted | Stage-3 Refuted | Minted IDs |
| :--- | ---: | ---: | ---: | ---: | :--- |
| **`AU-1B-4-1`** | 15 | 7 | 8 | 0 | `S-109..S-116` |
| **`AU-1B-4-2`** | 15 | 10 | 4 | 0 | `S-117..S-120` |
| **`AU-1C-2-1`** | 29 | 14 | 13 | 0 | `S-121..S-134` |
| **`AU-1C-2-2`** | 1 | 0 | 1 | 0 | `S-133` |
| **`AU-1C-3-1`** | 27 | 8 | 15 | 0 | `S-137..S-151` |
| **`AU-1C-3-2`** | 3 | 1 | 2 | 0 | `S-135`, `S-136` |
| **Total** | **`90`** | **`40`** | **`43`** | **`0`** | **`S-109..S-151`** |

## Severity & PR Overlap Breakdown (`S-109..S-151`)

- **Severity:** `CRITICAL` = **9**, `HIGH` = **29**, `MEDIUM` = **5**
- **PR Relation:** `NONE` = **39**, `OVERLAPS_OPEN_PR(...)_STILL_PRESENT` = **3**, `COVERED_BY_OPEN_PR(...)` = **1**
- **Consolidation / Refuted Sub-claim:**
  - `PKT-w71c3b-01` (`pHorseAlpha`) consolidated into `PKT-w71c3a-02` (`S-136`).
  - `PKT-w71c3b-04` (`S-147`) `DestroyMouseSpring:7155` `pw->MarkForWrite()` / `UnMarkForWrite()` **refuted** on MSVC x64 per `bhkWorld.h:487,490` (`if (this)`), driving the Playbook `v1.5` `FP-011` generalization.

## Stage-4 Runtime Proof Results (Wave 7 — `VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `origin/main` @ `81c0ecd`)

| `S-*` | Unit | Result | Run(s) | Guard Heap | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **`S-117`** | `AU-1B-4-2` | **CONFIRMED -> `G-184`** (`CRITICAL`) | `vib_run_10` | `0` | `0xC0000409` (`params=['0x2']`, `gs_report.c:220`, stack `TESForm.cpp:1651`/`1646`, `TESFile.cpp:981`, `4392.dmp`) on `W7S117LoadData.esp` |
| **`S-137`** | `AU-1C-3-1` | **CONFIRMED -> `G-185`** (`CRITICAL`) | `vib_run_14` | `1` | `0xC0000005` write AV (`0x26a33adc000`, `rva+0x8e5e6c [memcpy.asm:345]`, `29748.dmp`) on patched `weye.ess` `ccount=0xFF` |
| **`S-113`** | `AU-1B-4-1` | **CONFIRMED -> `G-186`** (`HIGH`) | `vib_run_11` | `0` | `0xC00000FD` (`rva+0x8110d7 [chkstk.asm:109]`, `18280.dmp`) on 146 B `W7S113PackEdid.esp` |
| **`S-112`** | `AU-1B-4-1` | **CONFIRMED -> `G-187`** (`HIGH`) | `vib_run_2` | `0` | `0xC0000409` (`params=['0x2']`, `gs_report.c:220`, stack `TES.cpp:1764`/`1753`, `2352.dmp`) on zero-mod `SaveWorld <300 'A's>` |
| **`S-130`** | `AU-1C-2-1` | **CONFIRMED -> `G-188`** (`HIGH`) | `vib_run_3` | `0` | `0xC0000409` (`params=['0x2']`, `gs_report.c:220`, `21792.dmp`) on zero-mod `SetActorFullName` + `sdt 9` + `tdt` |
| **`S-131`** | `AU-1C-2-1` | **CONFIRMED -> `G-189`** (`HIGH`) | `5`, `vib_run_8` | `0` | `0xC0000005` null read AV (`0xa8`, `rva+0x318076 [Actor.cpp:9828]`, `28208.dmp`) on zero-mod Skeleton + Shield/Torch + `kill` |
| **`S-115`** | `AU-1B-4-1` | `OPEN_REPRO_DEFERRED` | `vib_run_6` | `0` | `tll` twice on Main Menu exited `0` (did not reach `TQLS_LOADED`/`TQLS_TOBEFREED` at `TESTerrainLODQuad.cpp:537`) |
| **`S-120`** | `AU-1B-4-2` | `OPEN_REPRO_DEFERRED` | `12`, `vib_run_13` | `0` | `0x00049d04` unloaded; `0x14` `cFormType=0xFF` exited `0` |
| **`S-128`** | `AU-1C-2-1` | `OPEN_REPRO_DEFERRED` | `4`, `vib_run_9` | `0` | `vib_run_4` hit unrelated `ParallaxShader.cpp:3305` on `player.moveto 00185FE1`; `vib_run_9` direct `resurrect; resurrect 1` exited `0` |
| **`S-149`** | `AU-1C-3-1` | `OPEN_REPRO_DEFERRED` | `vib_run_7` | `0` | Main Menu `save` returned `You cannot save right now` (`TESScriptFunctions.cpp:660`) |

- **Bonus Unrelated Crash Observation:** `vib_run_4` (`F:\ViblivionQA\dumps\Oblivion64.exe.16272.dmp`, `MOD: vib_run_4`) hit a null-pointer read AV (`0xC0000005`, `params=['0x0', '0x0']`) at `rva+0x695566 [ParallaxShader.cpp:3305]` (`pPass->m_spPixelShader->GetShaderHandle()`) during `player.moveto 00185FE1`.
- **Wave 7 Stage-4 Precision:** **`6 / 6 = 100.0%`** decisive confirmed crashes (4 deferred due to repro gating/trigger preconditions; `0` refuted).
- **Cumulative Stage-4 Precision (Waves 1–7):** **`24 / 25 = 96.0%`** confirmed hits (`63` open `G-*`, `126` active `S-*`).

