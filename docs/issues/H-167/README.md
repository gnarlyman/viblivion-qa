# H-167: The viblivion Runner Strips `VK_RHI_*` Variables, So Vulkan Traces Need a Wrapper

| Field | Value |
|---|---|
| **ID** | `H-167` |
| **Domain** | Harness / QA Runner & Scripts (diagnostics) |
| **Category / Title** | The viblivion Runner Strips `VK_RHI_*` Variables, So Vulkan Traces Need a Wrapper |
| **Status** | **OPEN — low** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The G-80 trace needed a scratch wrapper to pass `VK_RHI_TRACE_FRAME` to `Oblivion64.exe`, because the runner strips `VK_RHI_*` from the environment. Proposed: an explicit allow-list option (e.g. `--vk-trace-frame N` or `VIBQA_PASS_ENV=VK_RHI_TRACE_FRAME`) recorded in the run summary, and excluded from run reuse.
