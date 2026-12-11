# G-103: 3rd-Person Camera Zooms Out Farther Than Vanilla and Snaps to 1st-Person Without Interpolation on Fast Scroll-In

| Field | Value |
|---|---|
| **ID** | `G-103` |
| **Domain** | Game Issue (candidate) / Camera & Input (3rd-Person Zoom) |
| **Category / Title** | 3rd-Person Camera Zooms Out Farther Than Vanilla and Snaps to 1st-Person Without Interpolation on Fast Scroll-In |
| **Status** | **OPEN — needs Retail parity & INI/camera check** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

User-reported 2026-12-10: scrolling out in 3rd-person appears to allow zooming farther than vanilla, and scrolling in quickly snaps straight to 1st-person from a distance without interpolating (an INI / camera setting may be involved). Needs a Retail `1.2.0416` parity check and a look at the zoom min/max bounds and scroll step / interpolation logic. Possibly related to the high-FPS camera work in `G-95`.

## Evidence & References

Reported 2026-12-10; `G-95`
