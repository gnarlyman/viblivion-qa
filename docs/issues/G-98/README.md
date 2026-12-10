# ~~G-98: Rendering / Shadows — `InsertActorsCloseToPlayer` Distance-Order NPC Shadow Fade~~

- **Status:** ~~**CLOSED UPSTREAM (PR #89 closed — original Oblivion behavior)**~~
- **Domain:** Non-Issue (Original Oblivion Behavior)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Summary

Original Oblivion behavior where `InsertActorsCloseToPlayer` inserts nearby actors without sorting by distance, causing NPC shadows to fade out when actor shadow slots saturate. Reproducer scenarios `s_shadow_fade_gif`, `s_shadow_fade_check`, and `s_shadow_fade_npc` were added in `e020501`; upstream [PR #89](https://github.com/new-coke/viblivion/pull/89) was closed without merging.

## Guarding Scenarios & Refs

- **Scenarios:** `s_shadow_fade_gif` ([scenarios/scripts/s_shadow_fade_gif.txt](../../../scenarios/scripts/s_shadow_fade_gif.txt)), `s_shadow_fade_check`, `s_shadow_fade_npc`
- **Upstream PR:** [PR #89](https://github.com/new-coke/viblivion/pull/89) (CLOSED)

## Visual Evidence

![NPC Shadow Fade Before vs After](shadow_fade_before_after.gif)
