# ~~I-03 (`P2`): Single `audio loadfail 1` in `s_wave2_services_progression_ui` (`V#289`) (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-09`**)~~

| Field | Value |
|---|---|
| **ID** | `I-03` |
| **Domain** | ~~Needs Triage~~ -> **Harness / QA** |
| **Category / Title** | Missing Optional Voice Probe Accounting |
| **Status** | **RECLASSIFIED -> `H-09` (RESOLVED)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Documented missing-BSA probes separated in `subsystem_diff.py` -> `V#348`/`V#368`/`V#370` **`100.0%` Audio**

## Evidence & References

[Triage `bef02d22`](conversation://bef02d22-1c95-4a70-9e8d-5056b31f7f65) -> `H-09`

## Detailed Notes (Section C — Triage Results (`I-01`..`I-05`: All `0` Engine Bugs — Crossed Out as `viblivion` Non-Issues))

### ~~I-03 (`P2`): Single `audio loadfail 1` in `s_wave2_services_progression_ui` (`V#289`)~~ (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-09`**)
- **Domain & PR Overlap:** **Harness / QA Issue** — *`FpsUnlock` Audio Metric Instrumentation & `subsystem_diff.py` Grading* (OpenAL backend `backenderr 0`, `shim.log` `openal=8/8`). Persists on `build_id = 11` (`V#305` `aud=87.5%`, plus newly non-crashing `s_render_debug_cmds` `V#296` `loadfail 2` on `PlaySound3D 0017D406` / `SpeakSound UIMenuOK`).
- **Root Cause (`file:line`):** `s_wave2_services_progression_ui` opens dialogue with `TestDenyiir` (`0x000281B2`), whose greeting (`INFO 0x000281A3`, `QUST 0x000281B1` `TestQA`) has `0` voice files in any BSA. Both vanilla `0x006AC610` ([cluster_006ac020.cpp:780-836](<local_artifact>)) and [AudioManager.cpp:1080-1104](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/Audio/AudioManager.cpp#L1080-L1104) probe `.mp3`/`.wav` and return `0x80004005`, but `AudioManager.cpp:1099` calls `FpsUnlock::CountAudio(AUDIO_LOAD_FAILED)`, causing [subsystem_diff.py:165-172](../../../src/vibqa/compare/subsystem_diff.py#L165-L172) to deduct `-12.5%` whenever dialogue accurately opens (`V#243` missed Denyiir -> `loadfail 0`, while `V#305` fixed lighting via PR `#9` + hit `loadfail 1`).
- **Visual & Log Evidence:** [i03_s_wave2_denyiir_f05305.png](<local_artifact>), [V#289 Harness.log](<artifacts_root>/artifacts/vib_run_289/Harness.log#L730), [V#305 Harness.log](<artifacts_root>/artifacts/vib_run_305/Harness.log#L730), [V#296 Harness.log](<artifacts_root>/artifacts/vib_run_296/Harness.log#L755-L791).
