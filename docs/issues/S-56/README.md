# S-56: `ShadowSceneNode::UpdateLight(NiLight*)` Missing Null Check on `pscenelight` When `apLight->GetAppCulled()` Is True

| Field | Value |
|---|---|
| **ID** | `S-56` |
| **Domain** | Game Issue (`viblivion`) / Vanilla Decompilation Bug |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |

## Summary & Static Proof
In `ShadowSceneNode::UpdateLight(NiLight* apLight)` (`src/BSShader/ShadowSceneNode.cpp:869-876`), `GetLight(apLight)` returns `0` whenever `apLight` is not currently registered in `lLightList`, yet line `872` checks `if (apLight->GetAppCulled()) pscenelight->RemoveAllTriShapes();` before testing `pscenelight != 0` (which is only tested on `else if (pscenelight)` at line `874`). When a torch/light `.nif` contains an embedded `NiPointLight` (`TESLight.cpp:881-887`) whose `AppCulled` flag (`m_uFlags & 1`) is set or animated by `NiVisController` (`NiVisController.cpp:47`) and `apLight` is removed from `lLightList` (via `PlayerCharacter::EnableTorchLight` at `PlayerCharacter.cpp:6173` or `RemoveAllLights` on cell transition at `TES.cpp:1191, 1349`), `Actor::UpdatePosition` (`Actor.cpp:15809`) calls `UpdateLight(plight->spLight)` and faults at `0x000000E4` inside `ShadowSceneLight::RemoveAllTriShapes()`.

## Chronological Witness (`T0..T3`)
- **T0 (`TESLight.cpp:881-896`):** Embedded `NiPointLight` with `AppCulled == true` bound to `REFR_LIGHT::spLight`.
- **T1 (`PlayerCharacter.cpp:6173` / `TES.cpp:1191`):** Light unlinked from `ShadowSceneNode(0)->lLightList`.
- **T2 (`Actor.cpp:15809`, `ShadowSceneNode.cpp:871-873`):** `GetLight(apLight)` returns `0`; `apLight->GetAppCulled()` branch calls `((ShadowSceneLight*)0)->RemoveAllTriShapes()`.
- **T3 (`ShadowSceneLight.cpp:160`):** Null `this` dereference at `+0xE4` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Equip a minimal `.esp`/`.nif` torch with an app-culled `NiPointLight` under `AttachLight` and toggle view / transition cells.
- **Oracle:** `0xC0000005` AV in `ShadowSceneLight::RemoveAllTriShapes`.

## Proposed Fix & Ripple Surface
- Guard `if (!apLight) return; ShadowSceneLight* pscenelight = GetLight(apLight); if (!pscenelight) return;` at entry to `ShadowSceneNode::UpdateLight` (`src/BSShader/ShadowSceneNode.cpp:871`).

- **Audit Unit / Packet:** `AU-0-4` / `PKT-au04-04` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
