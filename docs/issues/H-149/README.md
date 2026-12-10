# ~~H-149: Sweep Picks a Confirmed Scenario Whose Script No Longer Exists (`s_self_shadow_probe`)~~

| Field | Value |
|---|---|
| **ID** | `H-149` |
| **Domain** | Harness / QA Runner & Scripts (sweep) |
| **Category / Title** | Sweep Picks a Confirmed Scenario Whose Script No Longer Exists (`s_self_shadow_probe`) |
| **Status** | ~~**FIXED (sweep set)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Both H-141 rollout passes reported `s_self_shadow_probe` as `retail_failed`: `FileNotFoundError: Scenario script missing`. The scenario is no longer in `scenarios/index.json` and has no script in git (only `s_self_shadow_bias` was committed), but the DB still lists it as a confirmed scenario, so the sweep's default set includes it. Fix: build the default sweep set from scenarios whose script exists (or sync DB scenarios with `index.json` and mark missing ones retired), and report it as `skipped_missing_script`, not a Retail failure. Also: sweep reports record an empty `shim_dll_sha256` when the default DLL is used (pending confirmation by the H-141 mover worker). **Fix:** `_confirmed_with_scripts` in `cli.py` filters the default (no `--scenarios`) set of `sweep` and `compare-builds` to scenarios whose script exists, printing `[sweep] skipping <name>: confirmed in the DB but its script is missing`. An explicit `--scenarios` name is unchanged. Test: `tests/test_sweep_missing_script.py`; 260 pass. The empty `shim_dll_sha256` note stays open under the H-141 mover review.
