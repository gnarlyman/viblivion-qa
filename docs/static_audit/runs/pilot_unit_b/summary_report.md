# Pilot Unit B (`AU-1D-1`) — Static Audit Summary Report

- **Audit Unit:** `AU-1D-1` (OBSE core, co-save, mod table, arrays/strings & ephemeral refs — `18` files, `217.8 KB`, `~55.7K` tokens)
- **Pinned `origin/main` SHA:** `81c0ecdd926c42eb374478df328f85eb41ce26f0`
- **Playbook Version:** `v1.1` (`PB-001..PB-012`, `FP-001..FP-010`)
- **Pre-extracted PR Diffs:** `new-coke/viblivion#71` & `#144` (`pr_diffs_obse.txt`, `53,223 B`)

## Funnel Summary

| Stage | Model | Count | Details |
| :--- | :--- | ---: | :--- |
| Stage 0 | Python deterministic | `12` heuristics, `0` raw-ptr anchors | `AU-1D-1/stage0_heatmap.md` |
| Stage 1 | `Gemini Helium (High)` | `15` leads | `stage1_AU-1D-1.json` |
| Stage 2 | `Gemini Neon (Medium)` (2 clusters) | `2` killed (`FP-004` dormant), `1` deferred (`L01`), `12` packets | `stage2_cosave_serialization.md`, `stage2_runtime_eval.md` |
| Stage 3 | `Gemini Carbon (High)` (tool-free + 1 slice bounce) | **`11` `MINT_S_ISSUE` (`S-16..S-26`), `1` `DORMANT_BY_CALLERS`** | `stage3_{cosave,runtime}_{a,b}.json` |

## PR Overlap Breakdown (`S-16..S-26`)

| PR Relation | Count | Issues |
| :--- | ---: | :--- |
| `NONE` (queued for Stage 4) | **5** | `S-22`, `S-23`, `S-24`, `S-25`, `S-26` |
| `OVERLAPS_OPEN_PR(#N)_STILL_PRESENT` (queued for Stage 4) | **3** | `S-16` (`#144`), `S-17` (`#71`), `S-18` (`#71`) |
| `COVERED_BY_OPEN_PR(#71)` (tracked; skip dup Stage 4) | **3** | `S-19`, `S-20`, `S-21` |

## Stage-4 Runtime Proof Results (Waves 2–3 — Build `#355` `origin/main` @ `81c0ecd`)

| `S-*` | PR Relation | Result | Run(s) | Guard Heap | Evidence |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **`S-23`** | `NONE` | **CONFIRMED -> `G-169`** | `vib_run_13808` | `0` | `0xC0000409` / `30204.dmp` (`Commands_Script.cpp:206,211`) |
| **`S-17`** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` | **CONFIRMED -> `G-170`** | `vib_run_13813` | `0` | Hard hang at frame `182` (`0.0` FPS `13.3 s..40.5 s`) in `ReadGlobals` |
| **`S-18`** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` | **CONFIRMED -> `G-171`** | `vib_run_13814`, `13820` | `1` / `0` | Hang at frame `181` (`gh=1`); `+3,281 MB` commit spike (`691 -> 3,972 MB`) & ~7 s stall (`gh=0`) |
| **`S-26`** | `NONE` | **CONFIRMED -> `G-172`** | `vib_run_13819` | `0` | `0xC0000005` / `30212.dmp` (`rva+0x49e6ed [ExpressionEvaluator.cpp:812]`) |
| **`S-22`** | `NONE` | `OPEN_REPRO_DEFERRED` | `13810`, `13815`, `13818`, `13821`, `13824` | `0` | `v5` (valid `0002228F`/`00022296`) compiled & exited `0` |
| **`S-24`** | `NONE` | `OPEN_REPRO_DEFERRED` | `13812`, `13817`, `13822` | `1` | 3-attempt cap; needs minimal `.esp` OBSE script |
| **`S-16`** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` | `QUEUED_NEEDS_OBSE_DLL` | — | — | Needs callback-free x64 OBSE plugin DLL |
| **`S-25`** | `NONE` | `QUEUED_NEEDS_OBSE_DLL` | — | — | Needs x64 OBSE plugin / startup event |
| **`S-19..S-21`** | `COVERED_BY_OPEN_PR(#71)` | `SKIPPED_COVERED_BY_OPEN_PR` | — | — | Recheck on `#71` merge/close |

- **Pilot Unit B Stage-3 -> Stage-4 Decisive Precision:** **`4 / 4 (100.0%)`** (`S-23`, `S-17`, `S-18`, `S-26` confirmed; `0` refuted).
