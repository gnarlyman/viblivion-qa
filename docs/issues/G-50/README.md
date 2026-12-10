# ~~G-50: Magic — Console-Cast Bound Sword Not Yet in the HUD 42 Frames Later on viblivion (`s_wave4_bound_summon_fog_saveload`; G-36 family)~~

| Field | Value |
|---|---|
| **ID** | `G-50` |
| **Domain** | Game Issue (candidate) |
| **Category / Title** | Magic — Console-Cast Bound Sword Not Yet in the HUD 42 Frames Later on viblivion (`s_wave4_bound_summon_fog_saveload`; G-36 family) |
| **Status** | ~~**NON-ISSUE (game) → Harness H-109 (clock step)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w20: shot `f04099`, 42 frames after the console closes following `player.cast 000a97bd player` (`StandardBoundSwordExpert`): the HUD weapon icon is the Bound Sword in all 6 Retail goldens (`R#78`, `R#407`, `R#699`, `R#2110`, `R#2417`, `R#2794`) and still the fist in all 8 viblivion runs (`V#1523`, `V#1711`, `V#1909`, `V#2173`, `V#2647`, `V#2807`, `V#2826`, `V#2876`); both show it by `f04254` (sheet `workers\w20\bs_icon2.png`). A console cast has no cast animation, which moves G-36's open question to effect-apply timing (`BoundItemEffect::Update`, `fElapsedSeconds >= fAppearTime`, `BoundItemEffect.cpp:246-251`) rather than the release animation (checked against the assembly in G-36). H-74's zero-time frames are a plausible contributor (unproven). Also from w20: the b37 → b53 jump of this scenario (77.6 → 92.5) is mostly the comparator (`999888a`) plus frame-edge noise (Fire Storm explosion at `f06791` present in some runs of both engines). Probe: `s_bound_weapon_apply_timing`. **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** Bound Sword icon at f04099 on both engines in both passes (R#3143 vs V#4968/V#5077); `--no-retail-clock` (V#5179) brings back the fist with no icon. `Animation::Update` (`src/TESShared/Animation.cpp`) accumulates `time += fSecondsPassed` in float and moves to the next action only when `GetTime(next) < dTime` (strict). Retail's 16/17 ms steps reach the 42-frame (0.7 s, inferred) edge on frame 42; the exact-1/60 clock fires one frame later. The "42" is this animation edge.
