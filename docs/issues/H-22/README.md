# H-22 (`P3`): Same-Frame Shot vs Console (`0x29`) Phase Offset (`--shim`)

| Field | Value |
|---|---|
| **ID** | `H-22` |
| **Domain** | Harness / QA |
| **Category / Title** | Same-Frame Shot vs Console (`0x29`) Phase Offset (`--shim`) |
| **Status** | **OPEN (`viblivion-qa` only)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

When a scenario script captures a shot and presses `~` (`key_down 0x29`) on the same frame (`s_wave2_magic_vampire_shrine.txt` `@6424`, `@13506`, `@14856`), Retail captures before `0x29` opens the console while Viblivion's `sHarnessShots` lands 1 frame after, overlaying console text onto `[06]`, `[15]`, `[18]`

## Evidence & References

[s_wave2_magic_vampire_shrine.txt:199,417,471](../../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt#L199), [V#832 vib_f06997.png](<artifacts_root>/artifacts/vib_run_832/vib_f06997.png), [V#832 vib_f15015.png](<artifacts_root>/artifacts/vib_run_832/vib_f15015.png), [V#832 vib_f16365.png](<artifacts_root>/artifacts/vib_run_832/vib_f16365.png)

## Detailed Notes (Section D2 — Open Harness / QA / Oracle Items (`H-21`..`H-30`, Strictly in `viblivion-qa`))

- **H-22 (`P3`): Same-Frame Shot vs Console (`0x29`) Phase Offset (`--shim`)** — **OPEN (`viblivion-qa` only)**:
  - When a scenario script captures a shot and opens the console (`key_down 0x29`) on the exact same frame (e.g., [s_wave2_magic_vampire_shrine.txt](../../../scenarios/scripts/s_wave2_magic_vampire_shrine.txt) `@6424`, `@13506`, `@14856`), Retail captures the frame *before* `0x29` opens the console while Viblivion's timed `sHarnessShots` lands 1 frame *after*, overlaying console text onto `[06]` ([V#832 vib_f06997.png](<artifacts_root>/artifacts/vib_run_832/vib_f06997.png)), `[15]` ([V#832 vib_f15015.png](<artifacts_root>/artifacts/vib_run_832/vib_f15015.png)), and `[18]` ([V#832 vib_f16365.png](<artifacts_root>/artifacts/vib_run_832/vib_f16365.png)).
