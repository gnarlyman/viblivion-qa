# G-100: Self-Shadows On Cause Jarring, Constantly Shifting Blocky Shadows and Banding on Faces Even at High Shadow Filtering

| Field | Value |
|---|---|
| **ID** | `G-100` |
| **Domain** | Game Issue / Rendering / Shader (Self-Shadows) |
| **Category / Title** | Self-Shadows On Cause Jarring, Constantly Shifting Blocky Shadows and Banding on Faces Even at High Shadow Filtering |
| **Status** | **OPEN — needs motion-capture repro & triage (related to PR #81 / PR #88)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-10: with self-shadows enabled, even with high shadow filtering, faces show blocky shadows that change and shift in motion, plus banding where shades of shadow appear as distinct thick lines. Much more visible when speaking to an NPC whose face is partly lit from one side; needs motion capture (video / multi-frame) to see properly. Persists despite earlier self-shadow fixes ([PR #81](https://github.com/new-coke/viblivion/pull/81) merged; follow-up [PR #88](https://github.com/new-coke/viblivion/pull/88) / `G-97` open for clip-plane Z-fighting).

## Evidence & References

[PR #81](https://github.com/new-coke/viblivion/pull/81), [PR #88](https://github.com/new-coke/viblivion/pull/88) (`G-97`)
