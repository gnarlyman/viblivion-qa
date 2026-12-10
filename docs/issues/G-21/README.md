# ~~G-21 (`P1`): Startup Render-Thread Frame-4 Shader-Compile Heap Corruption (`0xC0000374`)~~

| Field | Value |
|---|---|
| **ID** | `G-21` |
| **Domain** | Game Issue |
| **Category / Title** | Startup / Vulkan Render-Thread & `MovieDecoder` Races |
| **Status** | ~~**MERGED ON `main` (PR #56 (`36e5600`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Added `AV_INPUT_BUFFER_PADDING_SIZE`, mutex-serialized shader worker queues, `RefCounted::TryAddRef()` CAS preventing `0->1` resurrection, `~VulkanDevice` live shader detaching, and `rhi::ShutdownForExit()`/`port::ShutdownPlatform()` in `WinMain`; `15/15` full + `3/3` fast-aborts + `.bik` playback pass (`exit=0`)

## Evidence & References

[PR #56](https://github.com/new-coke/viblivion/pull/56) (`ed1a180`+`8a16aed`) / [pr_vulkan_shader_worker_races.png](<artifacts_root>/artifacts/solid_5_issues/g21/pr_vulkan_shader_worker_races.png)

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-21 (`P1`): Startup Render-Thread Frame-4 Shader-Compile Heap Corruption (`0xC0000374`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Vulkan Render-Thread Pipeline/Shader Compilation / Heap Corruption*
- **Status:** **OPEN UPSTREAM — [PR #56](https://github.com/new-coke/viblivion/pull/56) (`fix/vulkan-shader-worker-races`, `ed1a180`+`8a16aed` Verified)**
- **Symptoms & Logs (`s_strafe` `V#775`, `build_id = 18`):** Crashed with `exit_code = 3221226356` (`0xC0000374`, `STATUS_HEAP_CORRUPTION`) after `3.10s` (`frames_run = 0`, `host_clean = 1`). [V#775 Harness.log](<artifacts_root>/artifacts/vib_run_775/Harness.log) ends immediately after `100.050 main menu up`, and [V#775 RHI.log](<artifacts_root>/artifacts/vib_run_775/RHI.log) stops right after `Vulkan: present #1..#3` and `Vulkan: render-thread compile in frame 4: 1 pipelines (0.02 ms), 1 shaders (7.22 ms), frame 9.57 ms` (`private 511 MB`, `VMA heap0 36.8/38.5 MB`, `0 MB freed`).
- **Historical Match:** Matches the identical startup frame-4 shader-compile `0xC0000374` crash seen on `b13` `s_crafting_spellmaking_enchant_sigil` ([`V#550`](<artifacts_root>/artifacts/vib_run_550), `3.02s`), and is distinct from `b16` `V#645` (`exit_code = 0`, `1.01s`, pre-`TES4_ALLOW_MULTI=1` single-instance early exit). See [sweep_pr_stack_9_24_34_35_v7_ws_report.md](../../../docs/reports/sweep_pr_stack_9_24_34_35_v7_ws_report.md).
- **Local Fix & Verification (`f513613`, No PR Opened):** Added `AV_INPUT_BUFFER_PADDING_SIZE` allocation padding in `MovieDecoder.cpp:460`, converted shader compile/destroy/buffer untrack state to atomic/serialized paths with ordered `StopShaderWorkers()` teardown (`VkDevice.cpp/h`, `VkPrewarm.cpp`, `VkProfile.cpp`, `VkResources.cpp`). Verified **`20/20` consecutive `s_strafe` runs (`V#906..V#925`) + `V#904` (`--guard-heap 2`) + `b28` `s_strafe` (`V#947` `96.12%` Head)** pass with `0` crashes ([08_g09_g12_g17_g18_g25_memory_x64.png](<artifacts_root>/artifacts/resolution_evidence/08_g09_g12_g17_g18_g25_memory_x64.png)).
