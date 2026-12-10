# ~~H-77: QA Comparator — HUD Pixel Gate Fails on the Scene Showing Through HUD Rectangles~~

| Field | Value |
|---|---|
| **ID** | `H-77` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Comparator — HUD Pixel Gate Fails on the Scene Showing Through HUD Rectangles |
| **Status** | ~~**FIXED (HUD template gate, see the H-77 commit)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`image_diff.py:722` fails a shot if any pixel in the six HUD rectangles differs by more than 4. The HUD widgets match; the failing pixels are the world and first-person hands visible through the rectangles (max diffs 112–219). 195 of 242 build-53 comparisons fail the gate on every shot. The gate is only counted (`hud_pixel_gate_failed_shots`, `orchestrator.py:472-475`) and changes no score, so the effect is a misleading report value. Fix: gate only opaque HUD pixels (per-widget alpha mask, or pixels constant across the Retail golden corpus). **Fixed (worker w37):** a shipped 640×480 HUD template (`src/vibqa/compare/data/hud_template_640x480.png`, built by `tools/build_hud_template.py` from 814 Retail shots of 70 scenarios: pixels whose colour repeats in ≥ 50% of shots, shrunk 1 px); a region is checked only when ≥ 50% of its template pixels match the Retail shot, and only those pixels (same ≤ 4 limit). A per-golden "static across shots" mask was tried first and rejected (still-camera scenarios make the world look static: 156 of 452 shots failed). Build 53 (277 pairs): 2,996 → 25 failing shots (11 pairs); all 25 are visible HUD differences (shorter health bar in `s_cave_crackedwood`, `s_death_load`, `s_wave3_underwater_stealth_mounted`; a menu over the HUD on viblivion only in services, guard_arrest_jail, keep_leyawiin). Limits: the crosshair and active-effect icons are no longer checked; other resolutions keep the old gate.
