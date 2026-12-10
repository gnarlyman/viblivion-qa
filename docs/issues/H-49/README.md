# H-49: QA Runner & Scripts — `s_wave2_magic_vampire_shrine` End Save Sometimes Refused ("You cannot save right now")

| Field | Value |
|---|---|
| **ID** | `H-49` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_wave2_magic_vampire_shrine` End Save Sometimes Refused ("You cannot save right now") |
| **Status** | **OPEN — scenario race (no game defect shown)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

In `10` of `40` viblivion runs (builds `4`, `16`, `23`, `34`, `37`) the final `save qa_end` prints `You cannot save right now`, so the save comparison scores `0` and the headline drops by ~`20` pp (vs Retail `R#2104`: runs that saved score `63.6..70.4`, refused runs `44.5..47.5`, same on builds `34` and `37`); Retail wrote the save in `5/5` captures. The refused runs show a Skingrad guard's arrest dialogue (`Go to Jail` / `Resist Arrest`) open from at least `f16365`, and `TESSaveLoadGame::GetSavingAllowed` refuses saves while a dialogue menu is open. The arrest comes from the scenario's earlier spells on guards; its `player.setcrimegold 0` at `f14884` is too late to stop a guard already coming. Not a build-`37` regression: build `37` `3/8` refused, all other builds `7/32`; when the save works, build `37` scores higher than build `34` (`67.6..70.4` vs `63.6..65.2`). The first two build-`37` runs both happened to be refused, which made it look like a drop. Retail's `0/5` is not significant at a ~25% rate (p ≈ `0.24`). Fix candidate: stop the arrest earlier in the script (clear crime gold right after the guard spells), which needs new Retail goldens.

## Evidence & References

`V#2714` (refused) vs `V#2715` (saved) final shots, Retail `R#2104`; `TESSaveLoadGame.cpp` `GetSavingAllowed`
