# S-55: `ShadowSceneNode::UpdateQueuedObjectLighting` Null `apSceneNode` Dereference (and `g_apShadowSceneNodes[3]` OOB Read) on Unshaded / Missing-Normal-Map `.nif` Geometry

| Field | Value |
|---|---|
| **ID** | `S-55` |
| **Domain** | Game Issue (`viblivion`) / Vanilla Decompilation Bug & Mod Mesh Crash |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `BUFFER_ARITHMETIC`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |

## Summary & Static Proof
`TES::AttachReference3D` (`src/TESShared/TES.cpp:3843`), `Main.cpp:3689`, `MiddleHighProcess.cpp:5742`, and `TESTerrainLODManager.cpp:1192` invoke static `ShadowSceneNode::UpdateQueuedObjectLightingList(..., 0)` -> `ShadowSceneNode::UpdateQueuedObjectLighting(apObject, 0)` (`src/BSShader/ShadowSceneNode.cpp:211-241`). When `apObject` is a `.nif` `NiTriBasedGeom` whose `NiShadeProperty` was not replaced by `BSShaderManager::PrepareObjectRecurse` (`BSShaderManager.cpp:2415`, e.g. missing `*_n.dds` normal map or untextured geometry causing `GetGeometryShaderType` at `BSShaderPPLightingProperty.cpp:844-868` to return `0`), `apObject->GetProperty(NiProperty::SHADE)` returns non-null `NiShadeProperty*` whose `GetShaderPropertyType()` is `0xFFFFFFFF` (`NiShadeProperty.h:76`). Line `218` sets `pProperty = 0`, leaving `apSceneNode == nullptr`, and line `231` immediately crashes reading `apSceneNode->lLightList.GetHeadPos()` (`0xC0000005` at `+0xE8`). Additionally, if `(pProperty->ulFlags >> 28)` is `>= 3`, `BSShaderManager::GetShadowSceneNode(ucIndex)` (`BSShaderManager.cpp:2778`) reads out-of-bounds past `static ShadowSceneNode* g_apShadowSceneNodes[3]`.

## Chronological Witness (`T0..T3`)
- **T0 (`BSShaderPPLightingProperty.cpp:865`, `BSShaderManager.cpp:2415`):** `GetGeometryShaderType` returns `0` (missing `_n.dds` or untextured mesh), leaving `NiShadeProperty` on `NiTriShape`.
- **T1 (`TES.cpp:3843`):** `UpdateQueuedObjectLightingList(pObj, 0)` calls `UpdateQueuedObjectLighting(pChild, 0)`.
- **T2 (`ShadowSceneNode.cpp:214-227`):** `pRaw` is non-null `NiShadeProperty*` (`GetShaderPropertyType() == 0xFFFFFFFF`), so `pProperty == 0` and `apSceneNode` remains `0`.
- **T3 (`ShadowSceneNode.cpp:229-231`):** `apSceneNode->lLightList.GetHeadPos()` dereferences `nullptr + 0xE8` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Enable a minimal `.esp` + `.nif` placing a `NiTriShape` with `NiShadeProperty` and no `_n.dds` normal map, then `PlaceAtMe` or `coc` into its cell.
- **Oracle:** `0xC0000005` AV at `ShadowSceneNode::UpdateQueuedObjectLighting`.

## Proposed Fix & Ripple Surface
- Return `true` in `ShadowSceneNode::UpdateQueuedObjectLighting` (`ShadowSceneNode.cpp:228`) whenever `!apSceneNode` (after attempting resolution), and bounds-check `(UInt32)aiIndex < 3` in `BSShaderManager::GetShadowSceneNode` / `BSShaderAccumulator::SetShadowSceneNode` (`BSShaderManager.cpp:2771-2780`).

- **Audit Unit / Packet:** `AU-0-4` / `PKT-au04-03` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
