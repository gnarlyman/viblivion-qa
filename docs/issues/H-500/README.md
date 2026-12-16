# H-500: `--weather-sync` stalls `@repro` scripts

- **Domain:** Harness / QA Runner & Scripts (`@repro` × weather pin). This ID is chosen high to avoid the other session's H-281+ range.
- **Status:** OPEN, found 2026-12-16 by the G-127 worker.
- **Finding:**
  - With `--weather-sync`, the runner's weather pin types into the console while an `@repro` script (run through `s_repro_idle_long`) is inside `@wait`.
  - This leaves a menu open, and the script stalls (V#10769–V#10771).
  - The G-127 repros were run without `--weather-sync` in an interior cell as a workaround.
- **Next:** skip or defer the weather pin while a `@repro` script is running, or let `@repro` own weather via its own commands. The repro guide already says to reapply weather and time inside the script.