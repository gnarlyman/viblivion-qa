# S-45: Unchecked Null Dereferences in `ModelLoader::LoadFlames`, `QueuedModel::Finish` / `QueuedDistantLOD::BuildDistantLOD` (`ConvertToFadeNode`), `FindKFModel`, and `QueueReference`

| Field | Value |
|---|---|
| **ID** | `S-45` |
| **Domain** | Game Issue (`viblivion`) / Asset & Null-Safety Hardening |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `MOD_LIMITS`, `RENDER_RESOURCE`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(upstream#105)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; overlaps `new-coke/viblivion#105` in `QueuedModel::Finish`** |

## Summary & Static Proof
1. `ModelLoader::LoadFlames` (`ModelLoader.cpp:4587-4608`) omits the `if (pflameObj)` guard present in `TESObjectREFR::AddFlames` (`6166`) and `RemoveFlames` (`4055`), crashing at `pflameObj->GetModel()` (`4599`) for any `FlameNode*` suffix outside `'0'..'9'` / `'A'..'K'` (e.g. `"FlameNode"`, `"FlameNode_01"`, `"FlameNodeLight"`).
2. `Model::InitModel` (`5051`) leaves `spObject3D == nullptr` when a NIF has `GetObjectCount() > 0` but no `NiNode`/`NiGeometry` (or missing `Marker_Error.NIF`), causing `ConvertToFadeNode()` (`4749`) to return `0` and crashing `QueuedModel::Finish` (`4897`, edited in `new-coke/viblivion#105`) and `QueuedDistantLOD::BuildDistantLOD` (`3126`).
3. `1.2` dropped `1.1`'s null guards in `ModelLoader::FindKFModel` (`3525-3540`) and `ModelLoader::QueueReference` (`5627-5638`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Spawn a minimal `.esp` object pointing to a NIF with `BSXFlags = 4` and a `NiNode` named `FlameNodeLight` via `player.placeatme`.
- **Confirming Oracle:** `0xC0000005` AV at `ModelLoader.cpp:4599`.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-09` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
