# ~~H-88: QA Runner & Scripts — `s_creature_brawl` Was an Uncontrolled Free-for-All~~

| Field | Value |
|---|---|
| **ID** | `H-88` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_creature_brawl` Was an Uncontrolled Free-for-All |
| **Status** | ~~**FIXED (scenario script)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker a022: the three Retail goldens (`R#610`, `R#2132`, `R#2376`) are pixel-identical, but viblivion runs differ from each other as much as from Retail. Eight live creatures plus NPC Aelwin fought each other and the player (pushed 180 u), so from f1469 each engine showed a different melee. `--thread-sched` makes viblivion repeatable (`V#3232` = `V#3233`, 73.11) but it still splits from Retail. **Fix:** `tai` before any `prid`; Aelwin disabled; all 8 creatures placed up front with the console open (IDs `FF0008FD`–`FF000904` in order) and disabled at once. Each creature in turn is enabled, pinned with `SetPos` / `SetAngle`, punched twice, shot, then disabled. A crab probe follows, and the console is closed before the end save. Trade-off: creature AI no longer runs. **Scores (H-83 shim):** old script `V#3296` vs `R#2132` 67.77 / 43.53 / 88.6 (old shim `V#3085` 70.90); new `R#3291` vs `V#3292` / `V#3295` **94.36 / 88.78 / 99.92** on both; new with `--thread-sched` `V#3294` 76.47 (see H-65 addendum). Side findings: H-89, H-90, G-61. Also: `tai` typed with a reference selected toggles only that reference (vanilla; `V#3249` 'Aelwin Merowald processing is Off'), so `s_combat_formulas_deterministic`'s `prid FF0008FD` then `tai` may freeze only the wolf. Check it.
