# ~~GH-#31: Rendering / Self-Shadow Depth Bias (`SIMPLESHADOW` `-0.0001f` removed)~~

- **Status:** ~~**MERGED ON `main` (PR #81, `Issue #31`)**~~
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Summary

Removed the `-0.0001f` depth bias on `SIMPLESHADOW` passes in `BSShader` that pulled occluded self-shadow geometry through convex surfaces and NPC eyes (upstream Issue #31, merged via PR #81). Note: removing `-0.0001f` completely exposed minor clip-plane Z-fighting in IC Market District, tracked separately in [G-97](../G-97/README.md) (`PR #88`).

## Guarding Scenarios & Verification

- **Guarding Scenario:** `s_self_shadow_bias` ([scenarios/scripts/s_self_shadow_bias.txt](../../../scenarios/scripts/s_self_shadow_bias.txt))
- **Upstream Links:** [Issue #31](https://github.com/new-coke/viblivion/issues/31) | [PR #81](https://github.com/new-coke/viblivion/pull/81)

## Visual Evidence

![Issue #31 Before vs After 4x Diff Summary](issue31_before_after_summary.png)
![Issue #31 Dialogue 145u Blink](issue31_blink_dialogue_145u.gif)
![Issue #31 Far 420u Blink](issue31_blink_far_420u.gif)
