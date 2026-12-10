# ~~R-07 (`P2-1`): Menu Backdrop Alpha Bleed & Local Map Grey Player Square (`s_menus_tabs`, `s_shop_wait`, `s_menus_tour`)~~

| Field | Value |
|---|---|
| **ID** | `R-07` |
| **Domain** | ~~Non-Issue / Resolved~~ |
| **Category / Title** | - |
| **Status** | **FIXED / NON-ISSUE** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Detailed Notes (Section E — Resolved / Merged on `main` (`f3128e1`) & Crossed-Out Non-Issues)

- ~~**R-07 (`P2-1`): Menu Backdrop Alpha Bleed & Local Map Grey Player Square (`s_menus_tabs`, `s_shop_wait`, `s_menus_tour`)**~~ — **NON-ISSUE (Zero `viblivion` Bug) / RESOLVED IN RETAIL ORACLE v5 (`d3d9.cpp` + `retail_oracle.py`)** — Verified in [Session `9a987ce7`](conversation://9a987ce7-f928-44aa-a934-9df05ed7d974): sepia 3D room backdrop and Weye Shack Local Map floorplan were accurate vanilla rendering obscured by `RENDER_WINDOW=1` skipping non-shot RT frames. Confirmed in sweep: `s_menus_tabs` (`V#252`: `99.61%` `NEAR_MATCH`, `99.22%` vis), `s_shop_wait` (`V#259`: `92.19%` head, `84.39%` vis).
