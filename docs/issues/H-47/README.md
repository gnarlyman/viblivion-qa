# H-47: QA Runner & Scripts — `s_door_exit` Loading-Screen Shot `f1393` Is Black on viblivion

| Field | Value |
|---|---|
| **ID** | `H-47` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_door_exit` Loading-Screen Shot `f1393` Is Black on viblivion |
| **Status** | **OPEN — investigating (no game defect shown)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

`f1393` is black in all `8` recent build-`16` runs and both build-`34` runs (`V#2630`, `V#2631`); Retail (`R#2380`) still shows the loading screen there and is black at `f1443`. Runs on builds `18`/`28`/`31` (`V#777`, `V#951`, `V#1019`) showed a dimming loading screen at `f1393`; those runs predate load-pause (`H-23`, default-on 2026-12-07), and all build-`16`/`34` runs have it on (`load_pause: start f=705 ... len=19`). viblivion's load is short (~`19` frames) and its loading screen shows at `f1353` like Retail's; the shot at `f1393` falls in the black fade after the load, which Retail reaches later. Next: take denser shots across the load on both engines to measure the fade length, before calling it timing or a game difference. **2026-12-08 (user: "desyncs after f1353, not counting the loading screen"; Opus subagent, load span re-checked):** no simulation desync after the load. Aligned on in-game frames, the cell change is on the same aligned frame (357) in Retail `R#2158`/`R#2380`/`R#583` and `V#2704`/`V#2630`/`V#2631`; walking stays at a 0/+1 frame offset (max ~3.4 units, one frame of walking), and the end pose matches (0.71 units, 0.000°). The `state_memory` score (66.96% on `V#2704`) comes from that one-frame `max_pos_drift`, a harsh comparator rule (`state_diff.py:941-950`; candidate fix: check neighbouring Retail frames while moving). The visual loss from `f1633` on has three parts: (a) builds `16`/`18`/`34` render ~12% darker (sky 212 vs 183); builds `28`/`31`/`37` match within 2–3 levels. Builds 31 and 37 both carry upstream PRs #53/#54 (gamma LUT, HDR luminance), which is likely what fixes it, not proven. (b) viblivion draws grass tufts near the fence and road that Retail shows none of, and they vary between viblivion runs; cause unknown (Retail stand-in vs viblivion). (c) the "Weye" place label stays longer on viblivion, likely because its timer runs during the load (Retail load ~104 frames, viblivion 17: `load_pause: start f=714 … end f=731 len=17` in `V#2704`). Next: one b37 run with grass toggled off after the load; check whether any Retail golden of an exterior scenario shows grass near the player.

## Evidence & References

[contact sheet](<artifacts_root>/artifacts/h47_door_exit_loading.png) (R#2380 / V#1019 / V#2631, frames `1323..1493`) **2026-12-08:** (b) is now repeatable in `s_door_exit` (same in both passes), pointing to H-158 grass chunk building; (c) the lingering "Weye" label is unchanged.
