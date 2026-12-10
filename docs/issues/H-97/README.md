# H-97: QA Runner & Scripts — `s_wave4_prison_crime_stats_menus`: Guard Arrest Raced; Bystanders and Release Weather Varied

| Field | Value |
|---|---|
| **ID** | `H-97` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — `s_wave4_prison_crime_stats_menus`: Guard Arrest Raced; Bystanders and Release Weather Varied |
| **Status** | **IMPROVED (scenario script); guard latency still varies** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker aea4: the punch came 42 frames after the guard was placed. From console close to dialogue, Retail takes 97 frames in all three goldens (`R#2939`, `R#2117`, `R#2798`) vs 126 / 136 on viblivion; `s_guard_arrest_jail`, which lets the guard settle for 120 frames, matches exactly. Aelwin (`00185fe1`) and Adamus Phillida (`00015eb0`) stood in different places, and the weather after release is random (`38EEF` vs `38EF0` / `38EF2`). **Fix:** disable Aelwin at 1038 (+98 after); the guard console moved 120 frames earlier; a console after release (`fw 00038EEE 1`, disable Adamus, `setcrimegold 0`) closed at 6681 (H-90). **Scores (current shim, golden `R#3329`):** before 80.29 / 78.07; after `V#3336` **97.39**, `V#3365` **97.29**, `V#3349` 85.80, `V#3375` 89.45. The low runs come from the guard approach still varying between two values on viblivion (208 vs 217 frames in `V#3349`, which shifted the jail segment past the comparator's 15-frame `max_shift`, see H-98) and a 9.27-unit release spot in `V#3375`. Save diffs are RNG (G-43): jail skill loss `Random() % 21` (`PlayerCharacter.cpp:7657-7680`, Retail `0x00670700`) and MageConvSystem `GetRandomPercent`. **Scenario defect, not fixed:** the LockPickMenu never opens on either engine (f3598 / f3700).
