# Tier-0 Wave 4 Direct Carbon High Audits — Summary Report (100% Tier-0 Complete!)

- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0`
- **Playbook Version:** `v1.3` (`PB-001..PB-012`, `FP-001..FP-012`)
- **Mode:** Direct `Gemini Carbon (High)` (completing **`7 / 7 = 100.0%`** of Tier 0)
- **Filtered PR Diffs:** `pr_diff_AU-0-1-1.txt` (`fork#42`, `#105`), `pr_diff_AU-0-3-1.txt` (`fork#16`), `pr_diff_AU-0-3-2.txt` (`#71`, `#105`, `#115`, `#146..#148`), `pr_diff_AU-0-4.txt` (`#115`, `fork#10`)
- **Deduplicated Against:** `G-154`, `G-157`, `G-160`, `G-161`, `G-164`, `G-165`, `S-1..S-36`

## Unit Outcomes

| Unit | Scope | Packets | `MINT_S_ISSUE` | `DORMANT_BY_CALLERS` | `REFUTED` | Minted IDs |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **`AU-0-1-1`** | `LipSyncBackgroundManager`, `ModelLoader.cpp` (`329.4 KB`) | `12` | `9` (`5 CRIT`, `4 HIGH`) | `2` | `1` | `S-37..S-45` |
| **`AU-0-3-1`** | `NiD3DPass`, `NiD3DShader`, `NiSmartPointer.h` (`147.0 KB`) | `5` | `1` (`1 CRIT`) | `3` | `1` | `S-46` |
| **`AU-0-3-2`** | `Main`, `AlignedNew16`, `CriticalSection` (`345.2 KB`) | `10` | `6` (`4 HIGH`, `2 MED`) | `2` | `2` | `S-47..S-52` |
| **`AU-0-4`** | `BSBatchRenderer`, `ShadowSceneNode`, `FpsUnlock*` (`148.9 KB`) | `9` | `4` (`1 CRIT`, `2 HIGH`, `1 MED`) | `3` | `2` | `S-53..S-56` |
| **Total** | `20` files (`970.5 KB`) | **`36`** | **`20` unique** | **`10`** | **`6`** | **`S-37..S-56`** |

## PR Overlap Breakdown (`S-37..S-56`)

| PR Relation | Count | Issues |
| :--- | ---: | :--- |
| `NONE` (queued for Stage 4) | **15** | `S-37..S-44`, `S-47`, `S-48`, `S-50`, `S-51`, `S-54..S-56` |
| `OVERLAPS_OPEN_PR(...)_STILL_PRESENT` | **5** | `S-45` (`#105`), `S-46` (`#115`, `fork#16`), `S-49` (`#115`), `S-52` (`#71`, `#146..#148`), `S-53` (`#115`, `fork#16`) |
| `COVERED_BY_OPEN_PR(...)` | **0** | — |

## New Negative Filter Candidates (for Playbook `v1.4`)

- **`AU-0-1-1` / `PKT-au011-12` — Permanently-Null By-Value Static Sentinel NiPointer:** Drop STATIC_NIPTR_ARRAY hits on function-local `static NiPointer<T> empty;` sentinels when the enclosing function returns `NiPointer<T>` by value (or `const NiPointer<T>&`) and zero statements assign a non-null pointer to the static variable, guaranteeing `m_pObject == nullptr` at CRT `atexit`.
- **`AU-0-3-1` / `PKT-au031-05` — Permanently-Null NiTArray::SetAt Function-Local Static NiPointer Sentinel:** Function-local `static NiPointer<T> null;` empty-slot sentinels inside `NiTArray<NiPointer<T>>::SetAt` specializations (e.g., NiD3DPass.cpp:96, NiD3DShaderConstantMap.cpp:84) are default-initialized to nullptr and never mutated; their atexit destructors check `if (m_pObject)` (false) and never touch destroyed NiTPool singletons.
- **`AU-0-3-2` / `PKT-au032-09` — FP-012 (MemoryHeap & static BSCriticalSection atexit lock lifetime; cache-line __declspec(align(128)) without over-aligned SIMD instructions):** BSCriticalSection (src/SDK/BSMemory/CriticalSection.h:15-39, CriticalSection.cpp:5-35) has consistent x64 layout across all TUs (sizeof == 0x100), matched g_formHeap scalar operator new/::operator delete across all 3 heap callsites (AudioManager.cpp:3087, BSThread.cpp:19, ModelLoader.cpp:5476), zero references to dead g_pFaceGenCS (Main.cpp:6264), and uncontended atexit lifetime (FP-012).
- **`AU-0-3-2` / `PKT-au032-10` — FP-005 / Stage-0 STATIC_NIPTR_ARRAY filter: exclude static NiPointers explicitly assigned 0 in WinMain / Main::~Main prior to Renderer::Kill and NiStaticDataManager::Shutdown:** WinMain (Main.cpp:5319-5320, 5338) and Main::~Main() (Main.cpp:4510-4516) explicitly zero Main's static NiPointer scenegraph roots before Renderer::Kill(true) (Main.cpp:5349) and NiStaticDataManager::Shutdown() (Main.cpp:5352), and TESObjectREFR::~TESObjectREFR() (TESObjectREFR.cpp:3261-3262) scrubs Main::pDebugTextReference on destruction.
- **`AU-0-4` / `PKT-au04-08` — Post-Loop Callback Dispatch After Read-Only List Selection Walk:** Drop `LIST_WALK_REENTRANT_DISPATCH` heuristic hits when the container loop body only reads element fields/getters to select a target pointer (`pBest`) and invokes the mutating callback (`Activate`, `RemoveItem`, `Kill`, etc.) strictly after the loop terminates.

## Stage-4 Runtime Proof Results (Wave 5 — Build `#355` `origin/main` @ `81c0ecd`)

| `S-*` | Unit | Result | Run(s) | Guard Heap | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **`S-51`** | `AU-0-3-2` | **CONFIRMED -> `G-174`** | `vib_run_13841` | `0` | `0xC0000409` `/GS` stack smash (`frames_run=209`, `26.15 s`, `30492.dmp`, `rva+0x810dc5 [gs_report.c:220]`) after `SetCellFullName` 220 `'A'`s + `sdt 0` + `tdt` |
| **`S-49`** | `AU-0-3-2` | **CONFIRMED -> `G-175`** | `vib_run_13844` | `1` | 20 s `RT watchdog` deadlock (`frames_run=221`, `82.63 s`, `0.0` FPS `30.2..77.4 s`, `13684.dmp`) after `ssg` -> `srp`; `OVERLAPS_OPEN_PR(#115)_STILL_PRESENT` |
| **`S-50`** | `AU-0-3-2` | `OPEN_REPRO_DEFERRED` | `vib_run_13843` | `1` | 97 steps (`99.61 s`) exited `0` cleanly |
| **`S-38`** | `AU-0-1-1` | `OPEN_REPRO_DEFERRED` | `13842`, `13845` | `1` | Attempt 1 (same-tick `Disable`) & attempt 2 (`Update3D` / `@wait 1f` `Disable`) exited `0` cleanly (0 script/ref errors) |

