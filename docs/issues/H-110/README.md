# ~~H-110: `s_wave3_underwater_stealth_mounted`: NPC AI and a `face` at a Horse About 1400 u Away~~

| Field | Value |
|---|---|
| **ID** | `H-110` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave3_underwater_stealth_mounted`: NPC AI and a `face` at a Horse About 1400 u Away |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In phase 1, the TestRangedDungeon NPCs ran live AI: head tracking at f2291 and an NPC position at f2815. In phase 3, `face 0004e28f` aimed at a horse that is never near the player and whose distance differs by build (Retail 1469.6 u, b53 1419.8, b39 / b40 858.9). The resulting 0.017 rad yaw difference cost the f7434–f7660 shots about 50%. Fix: global `tai` after `tgm`. The phase-3 `tai` (typed with the horse selected, so it would have switched AI back on) became `player.SetAngle Z -154`, and both `face` lines were removed. **Validated (build 53):** 82.10 → 88.30 / 88.30 (`R#3571` vs `V#3585` / `V#3614`; visual 72.4 → 83.7). Remaining: G-35 water depth (PR #47), G-39 grass at f7235 / f7310, and light-spell glow at f2778 / f2840 (not investigated).
