# S-44: `QueuedTreeBillboard::CreateBillboard` Null-Dereferences `GridDistantArray::spDistant3DNode` After `Main::ReloadDistantLOD`

| Field | Value |
|---|---|
| **ID** | `S-44` |
| **Domain** | Game Issue (`viblivion`) / Rendering & Modernization |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `RENDER_RESOURCE`, `TEARDOWN_ORDER`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 verification** |

## Summary & Static Proof
`Main::ReloadDistantLOD(true)` (`Main.cpp:6781-6798`, called live from `VideoMenu`) destroys and recreates `tes->pGridDistantArray` without cancelling in-flight `QueuedTreeBillboard` tasks. When Distant Land is toggled off (`!IsLandLODEnabled()`), `GridDistantArray::spDistant3DNode` remains `nullptr` (`GridDistant.cpp:117, 134`), and the next `QueuedTreeBillboard::CreateBillboard()` (`ModelLoader.cpp:5813-5815`) crashes deterministically on `pRoot->Update(0.0f, true)` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Teleport to `ChorrolExterior01` with Distant Land & Distant Trees enabled, immediately open Video Options while billboards are still streaming, toggle Distant Land OFF, and close the menu.
- **Confirming Oracle:** `0xC0000005` null dereference at `ModelLoader.cpp:5814`.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-08` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
