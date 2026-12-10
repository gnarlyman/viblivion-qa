# H-104: Save Play Time Lower on viblivion by a Fixed 2.4–3.9 s

| Field | Value |
|---|---|
| **ID** | `H-104` |
| **Domain** | Harness / QA Shim (suspected) |
| **Category / Title** | Save Play Time Lower on viblivion by a Fixed 2.4–3.9 s |
| **Status** | **OPEN — suspected, unproven** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The play-time counter in the end save is lower on viblivion by the same amount every run: −2.36 s in `s_death_load` and −3.93 s in `s_save_load_menus`. As a result, the load menu shows "Play Time 00:25:23" on Retail vs "00:25:22" on viblivion. The counter adds up `GetTickCount` deltas (`PlayerCharacter.h:1178`), so this is probably the virtual clock around loads (H-69 / H-98 family). Retail's `coc WarehouseCreatures` takes 112 frames while the shim's load pause holds 19; the comparator aligns that one offset, so it is expected.
