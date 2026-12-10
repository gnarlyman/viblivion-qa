# ~~H-95: QA Runner & Scripts — `s_npc_brawl` Was an Uncontrolled Six-NPC Melee~~

| Field | Value |
|---|---|
| **ID** | `H-95` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_npc_brawl` Was an Uncontrolled Six-NPC Melee |
| **Status** | ~~**FIXED (scenario script); trade-off: NPCs don't fight back**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker ab39: six hostile NPCs with AI on played a different fight on each engine from the second fight on (f1983+ scored 38–58%; the player was pushed up to 100 u; Hand To Hand skill use 2.4 vs 0.0/0.1). **Fix (H-88 pattern):** `tai` before any `prid`; Aelwin disabled; all six NPCs placed and disabled up front (`FF0008FD`..`FF000902`); then each in turn is enabled, pinned, punched twice, shot and disabled. An end probe reads `FF000902` and the console is closed before the save. This replaces w25's unapplied rewrite. **Scores (current shim):** before `R#2134` vs `V#3352` 78.53 / 65.95 / 87.29 (old shim `V#3222` 80.02); after `R#3358` vs `V#3360` / `V#3369` **96.16 / 92.37 / 99.92**, 9/9 shots byte-identical; the save hard gate now passes. What remains: leveled gear (RNG order, G-43; the end saves differ, e.g. `FF0008FF` `0x1e7ff` vs `0x12dd1e`), and knockback (G-61: Health 15.57 on both, Y -47.55 vs -31.33).
