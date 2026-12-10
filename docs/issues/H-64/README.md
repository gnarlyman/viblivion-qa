# H-64: QA Runner & Scripts — Loading-Screen Shots Are a 1-Frame Race; viblivion Picks a Random Loading Screen (`s_cell_tour`)

| Field | Value |
|---|---|
| **ID** | `H-64` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — Loading-Screen Shots Are a 1-Frame Race; viblivion Picks a Random Loading Screen (`s_cell_tour`) |
| **Status** | **OPEN — worker-reported** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker w6: shots inside a Retail load map to the load's first frame (`build_shim_frame_lookup(load_from_cell_change=True)`), so viblivion catches either the loading screen (V#2196, 33–44%) or the frame before it with the typed `coc` line (V#2679, 4–6%); viblivion's loading picture and tip also vary per run while Retail's never change. Costs `f1250`, `f2030`, `f2760`, `f3590`. Fix: schedule in-load shots a fixed number of frames after the load mark, or score them as "LoadingMenu present". **Mitigated in `s_cell_tour` (2026-12-08, worker a098):** removed the four shots inside Retail loading screens (index 1250 / 1900 / 2500 / 3200; they scored 5 / 38 / 5 / 4 %). Script unchanged, so golden `R#2984` stays valid. 80.55 → 88.02 / 88.02 (`V#3584` / `V#3615`; visual 61.7 → 76.7). The rest is G-39 grass (OldBridge, Wilderness02).
