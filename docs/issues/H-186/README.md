# H-186: `test_load_safe_pins_change_no_confirmed_scenario` Failed on `s_shadow_fade_gif`

| Field | Value |
|---|---|
| **ID** | `H-186` |
| **Domain** | Harness / QA Runner & Scripts (tests) |
| **Category / Title** | `test_load_safe_pins_change_no_confirmed_scenario` Failed on `s_shadow_fade_gif` |
| **Status** | ~~**RESOLVED IN `viblivion-qa`**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The test checks that H-142's load-safe weather pins (`c05a3b4`) leave every confirmed scenario's injected inputs unchanged, so goldens captured before H-142 stay valid. `s_shadow_fade_gif` (`e020501`, added after H-142) is confirmed and its pins differ, so the test failed on `main`. Its goldens were always captured with the load-safe pins, so the check does not apply. Fix: the test skips scenarios listed in `ADDED_AFTER_H142`. No runtime change.
