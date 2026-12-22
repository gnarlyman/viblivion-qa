# Tier-1 Wave 6 Full-Pipeline Audit (`Helium -> Neon -> Carbon`) — Summary Report

- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0`
- **Playbook Version:** `v1.4` (`PB-001..PB-012`, `FP-001..FP-013`)
- **Mode:** Full 3-stage pipeline (`Gemini Helium (High)` -> `Gemini Neon (High)` -> `Gemini Carbon (High)`) across 6 core units (`1.83 MB`, `14` files, `46,161` lines)
- **Open PR Sync:** `2026-12-22T02:44:09Z` (`10` upstream PRs incl. new `#155`, `9` fork PRs)
- **Ripples Consumed (`ADDRESSED`):** `RIP-001`, `RIP-002`, `RIP-005`, `RIP-087`, `RIP-103`
- **New Ripples Queued:** `128` (`RIP-110..RIP-237`)
- **New Dormant Records:** `25` (`22` Stage-2 Neon `dormant_shunt` + `3` Stage-3 Carbon `DORMANT_BY_CALLERS`)

## Unit Outcomes

| Unit | Stage-1 Leads | Stage-2 Killed | Stage-2 Packets | Unique `S-*` Minted | Stage-3 Dormant | Stage-3 Refuted | Minted Range |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **`AU-1A-1`** | 24 | 5 | 19 | 17 | 0 | 0 | `S-57..S-73` |
| **`AU-1A-2`** | 15 | 4 | 10 | 10 | 0 | 0 | `S-74..S-83` |
| **`AU-1B-1`** | 15 | 4 | 10 | 10 | 0 | 0 | `S-84..S-93` |
| **`AU-1B-2`** | 15 | 8 | 7 | 6 | 1 | 0 | `S-94..S-99` |
| **`AU-1B-3`** | 15 | 9 | 6 | 5 | 1 | 0 | `S-100..S-104` |
| **`AU-1C-1d`** | 15 | 10 | 5 | 4 | 1 | 0 | `S-105..S-108` |
| **Total** | **`99`** | **`40`** | **`57`** | **`52`** | **`3`** | **`0`** | **`S-57..S-108`** |

## Cross-Packet Deduplications & Consolidations

- **`PKT-au1a1b-01` -> merged into `PKT-au1a1a-03` (`S-59`):** `SaveGame:1018` + `UnloadForm:5873` `UInt16 isize += GetInitialDataSaveSize` wraparound (`CRITICAL`, `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`).
- **`PKT-au1a1b-07` -> consolidated into `PKT-au1a1a-06` (`S-62`) & `PKT-au1a1a-07` (`S-63`):** `m_pNumericIDArray` off-by-one `>` (`COVERED_BY_OPEN_PR(#144)`) and unchecked `ChangeData` `BufferHeader::iSize` consumer overreads (`OVERLAPS_OPEN_PR(#144)_STILL_PRESENT`).
- **Kept separate with cross-links:** `PKT-au1a1a-02` (`S-58`) vs `PKT-au1a1b-05` (`S-68`), `PKT-au1b2-01` (`S-94`) vs `PKT-au1b2-04` (`S-97`), `PKT-au1b1-02` (`S-85`, companion to `S-1`).

## Severity & PR Overlap Breakdown (`S-57..S-108`)

- **Severity:** `CRITICAL` = **16**, `HIGH` = **28**, `MEDIUM` = **8**, `LOW` = **0**
- **PR Relation:** `NONE` = **28**, `OVERLAPS_OPEN_PR(...)_STILL_PRESENT` = **17**, `COVERED_BY_OPEN_PR(...)` = **7**
- **Stage-3 `DORMANT_BY_CALLERS`:** `PKT-au1b2-05` (`TESObjectREFR::TransChangeCallback`), `PKT-au1b3-01` (`TESObjectCELL::ClearRefList`), `PKT-au1c1d-01` (`ExtraDataList::AddExtraCopy` `EXTRA_TRESPASS_PACKAGE`)
- **Playbook FP Candidates:** `0` new candidates proposed (Playbook remains `v1.4`).

## Stage-4 Runtime Proof Results (Wave 6 — Build `#355` `origin/main` @ `81c0ecd`)

| `S-*` | Unit | Result | Run(s) | Guard Heap | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **`S-76`** | `AU-1A-2` | **CONFIRMED -> `G-176`** | `vib_run_13846` | `0` | `0xC0000005` (`0xffffffffffffffff`, `rva+0xcee12 [TESFile.cpp:1399]`, `Oblivion64.exe(1).7896.dmp`) on unchecked `W6S76Xxxx.esp` |
| **`S-75`** | `AU-1A-2` | **CONFIRMED -> `G-177`** | `13847`, `vib_run_13853` | `1` | `0xC0000005` write AV (`0x1bd72d34000`, `rva+0x8e5f68 [memcpy.asm:408]`, `20432.dmp`) on checked `W6S75Decomp.esp` |
| **`S-80`** | `AU-1A-2` | **CONFIRMED -> `G-178`** | `13848`, `vib_run_13851` | `0` | Startup hang (`frames_run=0`, `35.82 s` timeout) on 77-byte `W6S80ZeroGrup.esm` (control non-master `.esp` passed in `14.08 s`) |
| **`S-81`** | `AU-1A-2` | **CONFIRMED -> `G-179`** | `vib_run_13849` | `0` | Startup hang (`frames_run=0`, `35.67 s` timeout) on unchecked disabled `W6S81SelfMaster.esm`; `OVERLAPS_OPEN_PR(#147, #148)_STILL_PRESENT` |
| **`S-101`** | `AU-1B-3` | **CONFIRMED -> `G-180`** | `vib_run_13850` | `1` | Binary `.ess`: `TestingHall` `CELL` (`000231AD`) `dataSize=331`, `b'\x04AAAA'` + `256` B slab tail |
| **`S-73`** | `AU-1A-1` | **CONFIRMED -> `G-181`** | `vib_run_13850` | `1` | Binary `.ess`: `SaveHeader` `pcLocation` truncated to `b'\x05AAAAA'` (no NUL); `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **`S-107`** | `AU-1C-1d` | **CONFIRMED -> `G-182`** | `13852`, `vib_run_13856` | `1` | `0xC0000005` UAF (`rva+0x19e038 [TESScriptFunctions.cpp:3419]`, `9628.dmp`); `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **`S-106`** | `AU-1C-1d` | **CONFIRMED -> `G-183`** | `13854`, `vib_run_13857` | `1` | `0xC0000005` UAF (`rva+0x473aab [Commands_MiscReference.cpp:91]`, `17368.dmp`); `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **`S-61`** | `AU-1A-1` | `OPEN_REPRO_DEFERRED` | `vib_run_13855` | `1` | `@tap esc` unsupported in `Repro.cpp` (`exit=0`) |

**Wave 6 Stage-4 Precision:** **`8 / 8 = 100.0%`** decisive hits (cumulative across Waves 1–6: **`18 / 19 = 94.7%`**).

