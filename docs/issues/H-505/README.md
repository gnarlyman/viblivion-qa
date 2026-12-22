# H-505 — Closed-console log lines differ from Retail captures

- Harness / QA Comparator (console log source)
- **Open** · low priority.
- `Interface.cpp` lines 2021–2034

Console prints appear in the game log even with the console closed. Retail only exposes visible text in captures.

For example, `MoveToNextLowPathStep: SUCCESS` can appear only in `Harness.log`. Exclude hidden prints from comparisons against visible console output. The original audit is in `E:\ViblivionQA\scratch\aiaudit\NOTES.md`.
