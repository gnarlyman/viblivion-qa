# H-178: Virtual `GetTickCount` Starts From the Real Tick Count, So Absolute Values Differ Per Run

| Field | Value |
|---|---|
| **ID** | `H-178` |
| **Domain** | Harness / QA Shim (low) |
| **Category / Title** | Virtual `GetTickCount` Starts From the Real Tick Count, So Absolute Values Differ Per Run |
| **Status** | **OPEN (low)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

The shim's GetTickCount base is the real tick count at startup (`vib_sdl2_shim.cpp:3742`), so `GetTickCount() % 7` in the sound-variant choice (`TESGameSound.cpp:915`) differs per run. Affects only sound variants (inferred minor). Fix: start the virtual tick count at a fixed value. Also: the ">64 QPC calls per frame" safety valve fires every main-thread frame, so a QPC count that depends on worker timing would leak real time; the H-170 drain removes that (inferred).
