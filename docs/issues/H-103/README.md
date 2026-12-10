# ~~H-103: `s_death_load` and `s_save_load_menus` Depended on Creatures With AI On~~

| Field | Value |
|---|---|
| **ID** | `H-103` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_death_load` and `s_save_load_menus` Depended on Creatures With AI On |
| **Status** | ~~**FIXED (scenario scripts)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Wolf AI in `s_death_load` pushed the player at different times (Retail from world frame ~650, viblivion ~900), and the nine warehouse actors in `s_save_load_menus` fought in one pile (shots 9–49%). Even with `tai` alone they pushed each other into different orders, and created-ref IDs allocated during gameplay differ between engines (Marauder `FF000900` on `R#2951` vs `FF0008FE` on `V#3354`). Fix (H-88 / H-94 pattern): global `tai`, then pin the wolf `FF0008FD` with `prid` / `SetPos` / `SetAngle`; the post-load walk is a 6-frame W tap. In `s_save_load_menus` all nine actors are placed while the console is open (`FF0008FD`–`FF000905`, base forms confirmed in the end saves), disabled, then enabled, pinned and fought one at a time. The combat shot moved to `@7291`, because Retail itself varied at mid-punch (`R#3380` 73.26 vs `R#3409` 60.66). Trade-off: the creatures no longer fight back. **Validated (build 53):** `s_death_load` 80.66 → 91.24 / 91.15 (`R#3387` vs `V#3395` / `V#3400`), no hard gate. `s_save_load_menus` 85.59 → 92.28 three times (`R#3386` / `R#3402` vs `V#3396` / `V#3401` / `V#3408`). Its remaining hard gate is Hand To Hand skill use (G-63). The death-camera shots stay low (G-66).
