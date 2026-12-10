# G-97: Rendering / Shader — Clip-Plane Z-Fighting on `SIMPLESHADOW` After PR #81

- **Status:** **OPEN UPSTREAM — [PR #88](https://github.com/new-coke/viblivion/pull/88)**
- **Domain:** Game Issue (`viblivion`)
- **Backlog:** [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md)

## Summary

Following the removal of `-0.0001f` depth bias on `SIMPLESHADOW` passes in PR #81 ([GH-#31](../GH-31/README.md)), coplanar geometry in Imperial City Market District exhibited clip-plane Z-fighting flicker. Upstream open [PR #88](https://github.com/new-coke/viblivion/pull/88) (`BSShader: use -2 ULP depth bias on SIMPLESHADOW to fix clip-plane Z-fighting (#81)`) resolves the flicker.

## Guarding Scenarios & Refs

- **Scenario:** `s_pr81_icmarket_flicker` ([scenarios/scripts/s_pr81_icmarket_flicker.txt](../../../scenarios/scripts/s_pr81_icmarket_flicker.txt))
- **Upstream PR:** [PR #88](https://github.com/new-coke/viblivion/pull/88) (OPEN)

## Visual Evidence

![PR #81 / #88 IC Market Clip-Plane Z-Fighting Before vs After](pr81_zfight_before_after.gif)
