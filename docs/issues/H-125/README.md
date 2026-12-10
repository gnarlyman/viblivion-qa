# ~~H-125: `s_g60_roxey_hearth_probe`: Inn NPC Placement Pulled the Chase Camera In~~

| Field | Value |
|---|---|
| **ID** | `H-125` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_g60_roxey_hearth_probe`: Inn NPC Placement Pulled the Chase Camera In |
| **Status** | ~~**FIXED (scenario script) in `41fd82c`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Reported by the user ("desynced pretty bad"). With `tai` the inn NPCs are frozen, but they are placed differently at cell load (H-86 / G-43 mechanism; end-save gaps 138 u and 184 u). The third-person camera snaps in on NPC pick hits, so viblivion's camera was pulled in at f2133/f2253 although the player positions matched to about 0.01 u. Fix: the existing `tgm` console disables 8 inn NPCs (0x2C8D0–D3, 0x30020, 0x30021, 0x389BE, 0x18BA8D). The walk shifts +840 frames, a multiple of 3, to keep Retail's 16/17/17 ms phase. Trade-off: the inn has no NPCs. Before: R#3468 vs V#4148, 82.03 / 71.16 / 89.87. After: R#4291 vs V#4292 and V#4294, **85.07 / 77.21 / 89.89** on both passes (byte-identical). The residual is G-60's knife-edge: with the Retail clock, viblivion creeps 0.015 u slower and climbs at +238 vs Retail's +234 (suspected clock phase, unverified). A +838 shift gives 99.57 because neither engine climbs, but then the probe no longer shows G-60, so it was not kept.
