# H-500: `--weather-sync` stalls `@repro` scripts

- **Domain:** Harness / QA Runner & Scripts (`@repro` × weather pin). This ID is chosen high to avoid the other session's H-281+ range.
- **Status:** ~~Open~~ Fixed on main by [#26](https://github.com/gnarlyman/viblivion-qa/pull/26) (`f6449ab`).
- **Finding:**
  - With `--weather-sync`, the runner's weather pin types into the console while an `@repro` script (run through `s_repro_idle_long`) is inside `@wait`.
  - This leaves a menu open, and the script stalls (V#10769–V#10771).
  - The G-127 repros were run without `--weather-sync` in an interior cell as a workaround.
- **Fix:** viblivion-qa PR [#26](https://github.com/gnarlyman/viblivion-qa/pull/26) (`4b07053`). With `--weather-sync`, runs whose `General:sHarnessConsole` starts the `repro` command skip the runtime pins and record `weather_pin_skipped: "repro"`. Verified: V#10951 (`@repro` completes) and V#10952 (`s_walk` still pinned).
