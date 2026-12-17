# H-502: typed console commands lose characters when Enter comes too soon

- **Domain:** Harness / QA Runner & Scripts (console `text` input). This ID is chosen high to avoid the other session's H-281+ range.
- **Status:** OPEN, found 2026-12-16 during [G-106](../G-106/README.md).
- **Finding:**
  - Scenario `text` events reach the console at about one character per 2.5 frames.
  - A generator that schedules the Enter key a fixed number of frames after the text truncates longer commands. For example, `... 2155` was executed as `... 215`.
  - The G-106 generator now scales the Enter delay with command length (`E:\ViblivionQA\scratch\g106\gen_scenario.py`, local).
- **Next:** have the scenario compiler or runner place the Enter after the last character has been delivered, or warn when a command's Enter comes before `len(text) * 2.5` frames.