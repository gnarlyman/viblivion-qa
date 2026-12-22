# Tier-0 Wave 3 Direct Carbon High Audits — Summary Report

- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0`
- **Playbook Version:** `v1.2` (`PB-001..PB-012`, `FP-001..FP-011`)
- **Mode:** Direct `Gemini Carbon (High)` (skipping Stage-1/2 funnel for core Tier-0 concurrency/memory units)
- **PR Diff Cross-Checked:** `gnarlyman/viblivion#42` (`pr_diff_fork42.txt`)
- **Deduplicated Against:** `G-164` (`ModelMap`), `G-165` (`RefMap`/`TaskMap` residual non-atomic reader copy), `S-1..S-26`

## Unit Outcomes

| Unit | Scope | Packets | `MINT_S_ISSUE` | `DORMANT_BY_CALLERS` | `REFUTED` | Minted IDs |
| :--- | :--- | ---: | ---: | ---: | ---: | :--- |
| **`AU-0-3-3`** | `MemoryHeap`, `MemoryPool` (`84.9 KB`) | `5` | `1` | `3` | `1` | `S-27` |
| **`AU-0-1-2`** | `ThreadSafeStructures`, `BSTreeManager`, `ModelLoader.h` (`247.0 KB`) | `8` | `6` | `2` | `0` | `S-28`, `S-29`, `S-30`, `S-31`, `S-32`, `S-33`* |
| **`AU-0-2`** | `IOManager` (`63.1 KB`) | `7` | `4` | `2` | `1` | `S-33`*, `S-34`, `S-35`, `S-36` |
| **Total (deduplicated)** | `11` files (`395.0 KB`) | **`20`** | **`10` unique** | **`7`** | **`2`** | **`S-27..S-36`** |

\* `PKT-AU-0-2-04` (`IOManager.cpp`) and `PKT-au012-06` (`ThreadSafeStructures.{h,inl}`) were merged into **`S-33`** (`OVERLAPS_OPEN_PR(fork#42)_STILL_PRESENT`).

## PR Overlap Breakdown (`S-27..S-36`)

| PR Relation | Count | Issues |
| :--- | ---: | :--- |
| `NONE` (queued for Stage 4) | **8** | `S-27` (`wm 0` 1-line console), `S-29`, `S-30`, `S-31`, `S-32`, `S-34`, `S-35`, `S-36` |
| `OVERLAPS_OPEN_PR(fork#42)_STILL_PRESENT` (queued for Stage 4) | **1** | `S-33` |
| `COVERED_BY_OPEN_PR(fork#42)` (tracked; skip dup Stage 4) | **1** | `S-28` (`RefMap` pre-unlink `Data = 0` & `pDeleteHead` aliasing) |

## New Negative Filter Candidate (`FP-012` Candidate for Playbook `v1.3`)

- **`PKT-AU-0-3-3-05` (`REFUTED`):** Under `#ifdef VIBLIVION`, `MemoryHeap::InitHeap` (`src/SDK/BSMemory/MemoryHeap.cpp:430-439`) sets `uiHeapSize = 0` and `bNoPools = 1` and returns early, permanently bypassing the 28-bit `Block` slab allocator, all `MemoryPool` instances (`g_apPoolsByAddress[addr >> 24]`, 4-byte alignment, `DeletePools`), and slab unmapping at `atexit`.
- **`PKT-AU-0-2-07` (`REFUTED`):** `sprintf(acMessage, ...)` at `IOManager.cpp:279` uses only bounded integer specifiers (`%08X`, `%i`) into `char[MAX_PATH]`.

## Stage-4 Runtime Proof Results (Wave 4 — Build `#355` `origin/main` @ `81c0ecd`)

| `S-*` | Unit | Result | Run(s) | Guard Heap | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **`S-27`** | `AU-0-3-3` | **CONFIRMED -> `G-173`** | `vib_run_13823` | `0` | `wm 0` printed `422.137 MB` on `34,124.20 MB` free host (`mod 4096 = 1,356.199 MB` before ~934 MB startup) |
| **`S-30`** | `AU-0-1-2` | `OPEN_REPRO_DEFERRED` | `13825`, `13827` | `1` / `2` | Both exited `0` (no `GuardHeap.log`) quitting 3 frames after `coc ICWaterfront02` |
| **`S-29`** | `AU-0-1-2` | `OPEN_REPRO_DEFERRED` | `13826`, `13830` | `1` | Attempt 2 (`AnvilExterior01`, 205 steps) exited `0` cleanly |
| **`S-34`** | `AU-0-2` | `OPEN_REPRO_DEFERRED` | `13828`, `13838` | `1` | Attempt 2 (`ICWaterfront02`, 140 steps, `iPostProcessMilliseconds=0`) exited `0` cleanly |

