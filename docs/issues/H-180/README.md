# H-180: UI-Timing Shots Flip by Exe and Show Up as Consistent Build Movers

| Field | Value |
|---|---|
| **ID** | `H-180` |
| **Domain** | Harness / QA Comparator (build-vs-build noise) |
| **Category / Title** | UI-Timing Shots Flip by Exe and Show Up as Consistent Build Movers |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Some shots land on one of two UI states fixed per exe but varying between builds with no related code change: the `s_progression_21skills_levelup` f4227 skill tooltip (missing on builds 53/69/80, present on 63/81), and `s_door_exit` and `s_spawn_guard_fp`. Two passes of one build agree, so compare-builds reports them as consistent movers. Fix: move these shots off the UI transition, or flag shots whose result is bimodal across builds. Also note for build-vs-build work: `visual_pct` changes when exemptions change (e.g. `s_menus_tour` 94.36 → 99.25 with pixel-identical shots after H-160); use `raw_pct`, or re-score both sides (H-176).
