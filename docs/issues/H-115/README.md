# ~~H-115: `s_economy_barter_haggle_services`: the Repair Menu Shot Shows the Dialogue Topic List Since H-98~~

| Field | Value |
|---|---|
| **ID** | `H-115` |
| **Domain** | Harness / QA Shim (H-98 side effect) |
| **Category / Title** | `s_economy_barter_haggle_services`: the Repair Menu Shot Shows the Dialogue Topic List Since H-98 |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Bisected with the exact clock: the parent of `531c4aa` gives 99.55 (`V#3876`); H-98 `531c4aa` gives 97.15 (`V#3877`); H-100 also 97.15 (`V#3878`). The `repair_service_open` shot (f6158, diff 62.3) shows the dialogue topic list instead of the Repair menu. The H-98 end-hold (one extra held frame after a load) probably shifts the repair click relative to the menu by one frame (inferred). The Retail clock itself costs only 0.18 (96.97). Fix: move the click or the shot by a frame or two in the scenario, or check H-98 / H-102 handling of the dialogue → service-menu transition. **Fix (2026-12-08, worker a5ad):** a probe run with extra shots (`V#3885`) shows Denyiir still saying "Another satisfied customer." at f6110 and f6122. The Repair click at f6119 only dismisses that line, so f6140 shows the topic list. The line ends within a frame or two of the click, and H-98's one-frame hold moves the click to the wrong side (inferred). The Repair click and everything after it are now 60 frames later, and the shot moved from 5898 to 5958. Result: 96.97 → 99.44 / 99.45 (`R#3887` vs `V#3897` / `V#3910`); the repair shot scores 99.06.
