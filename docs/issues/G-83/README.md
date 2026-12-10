# G-83: `disable` on a Script-Placed NPC With AI Off Sets the Disabled Flag But Leaves It Drawn

| Field | Value |
|---|---|
| **ID** | `G-83` |
| **Domain** | Game Issue? / AI / Ownership (candidate) |
| **Category / Title** | `disable` on a Script-Placed NPC With AI Off Sets the Disabled Flag But Leaves It Drawn |
| **Status** | **OPEN — candidate, not reproduced standalone** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `s_wave3_particles_magic_effects` (V#5831), `prid 000b166f` + `disable` with global `tai` sets the disabled flag (0x800) in the end save, yet the NPC is still drawn at f9352. Not checked on Retail and not reproduced standalone in `Oblivion64.exe`. To check: in Oblivion64, `coc` to the cell, `tai`, `prid 000b166f`, `disable`, and see whether the actor stays visible. The scenario now moves it with SetPos instead (H-164).
