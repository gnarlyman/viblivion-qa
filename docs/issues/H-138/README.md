# H-138: `s_render_material_decal_zoo_locked`: `00066A0E.moveto player 60 28 0` Fails on Every Current Run

| Field | Value |
|---|---|
| **ID** | `H-138` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_render_material_decal_zoo_locked`: `00066A0E.moveto player 60 28 0` Fails on Every Current Run |
| **Status** | **OPEN** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found by the H-136 scan: `Script command "00066A0E.moveto" not found` on every viblivion run of the current script (V#3920–V#4621, V#4796, V#4863; builds 53 and 63). Every failing reference that starts with a digit uses dot syntax (`00066A0E.moveto`, `000472BA.GetDisabled`, `00185fe1.disable`, `000281b2.SetRestrained`); the console parser apparently needs `prid` + bare command, or `player.`-style names. Whether Retail fails the same way can't be checked (H-139), so the wolf may never be brought in on either engine. Fix: switch to `prid <id>` + `moveto player …` (watch H-118) and re-capture. Audit other scripts for `<digit-hex>.cmd` syntax.
