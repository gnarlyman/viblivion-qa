# {ID}: Crash while drawing a Storm Atronach (null lighting property in Lighting30Shader)

**Classification:** Game Issue, Rendering / Shader. Seen once. Retail not compared.
**Build:** #404 (qa-live-rc6, `187b6cd9`). No earlier AI-play session crashed at this address.

## What happens
Access violation, reading address `0x38`, in the middle of a fight with a Storm Atronach outside Kvatch (exterior cell `0005CF72`), one frame after a power attack was struck. The game had run for about 10 minutes.

## Where
`Oblivion64.exe+0x6cfb6c`, `Lighting30Shader::SetupTransformations`, `Lighting30Shader.cpp:1315`:

```cpp
BSShaderProperty* pLighting = iLighting ? pProperty : 0;
SInt32 iPassType = g_iShaderMode;
bool bSkinned = (pLighting->ulFlags & 2) > 0;   // pLighting is null
```

`pLighting` is null when the geometry has no shade property, or one whose type is not `0xA`. The code then reads its flags without a check.

The stack scan (may hold stale values) goes through `NiDX9Renderer.cpp:5610`, `BSShaderLightingProperty.cpp:577`, `BSShaderAccumulator.cpp:536` and `:2180`, `ShadowSceneNode.cpp:660`, `Main.cpp:3668`. A geometry named `Rock Spine C:0` is on it, which looks like a part of the atronach.

## Not known
- Which of the two cases it is (property missing, or of another type), and what changed it. The atronach was being hit by an enchanted weapon at the time, so an effect shader on it is one thing to look at. This is a guess.
- Whether a null check is enough, or hides a pass that is queued for a geometry whose property has changed.
- Whether vanilla can crash the same way.

## Reproduction
None yet. To try, in the game only: `player.placeatme 0001FF23 1`, then fight it with a weapon that has a magic effect.

## Evidence
- Dump: `F:\ViblivionQA\dumps\kept\batch1_knight_106\Oblivion64.exe.31948.dmp` (full, 1.4 GB)
- Session: `batch1_knight_106`, turns 3058-3071; last frame `frames\t0825.png`, with the atronach filling the view
- Ticket: `crash:b404:oblivion64.exe+0x6cfb6c` in `queue:engineering`

## Resolution
- **Root cause (proven from `Oblivion64.exe.31948.dmp`):** Main thread (`tid=24780`) crossed exterior cell boundary `Y = -8192.0`, so `TESObjectCELL::AttachReference3DToQuad` (`TESObjectCELL.cpp:3264-3266`) replaced `Rock Spine C:0`'s `NiPropertyState` (`0x1bafeefee60`) and parked it in `g_kRtParked[16]` (`rc == 0`). `NiGeometry::GetPropertyState()` and `GetEffectState()` returned `NiPointer<...>` by value; `Lighting30Shader::UpdateTexEffectConstants` (`Lighting30Shader.cpp:1027`) bumped `rc 0 -> 1 -> 0` on render thread (`tid=24920`). Because `ParkDelete()` (`Main.cpp:893`) only parks on `g_kRtMainId`, the render thread freed `0x1bafeefee60` mid-draw, zeroing `m_aspProps[0..9]` so `SetupTransformations` (`Lighting30Shader.cpp:1315`) dereferenced null `pLighting->ulFlags` (`0xC0000005` reading `0x38`), while `0x1bafeefee60` was reallocated for `Rock Spine F:0` and left queued in `g_kRtParked[16]` for double-free.
- **Fix (`gnarlyman/viblivion#114`, commit `89b17fb`, `standalone` + `qa-soaking`):** Under `#ifdef VIBLIVION`, return raw pointers from `NiGeometry::GetPropertyState()` / `GetEffectState()` in `NiGeometry.h` (guarding out-of-line `NiRenderer.cpp` definition with `#ifndef VIBLIVION`), and add `#ifdef VIBLIVION` null guards in `Lighting30Shader.cpp` (`PreProcessPipeline`, `SetupTransformations`, `UpdatePipeline`, `UpdateTexEffectConstants`) and `ShadowLightShader.cpp` (`UpdateTexEffectConstants`).
- **Verification:**
  - Repro script & screenshot hosted in `gnarlyman/viblivion-qa#169` (`22fb0ad4`): `docs/assets/repro_g212_texeffect_cell_boundary.txt` and `docs/assets/g212_storm_atronach_texeffect_after.png`.
  - **Before (`qa-live-rc6`, Build `#404`):** `V#15497` (400-cycle) and `V#15499` (compact 50-cycle) both crashed at `Oblivion64.exe+0x6cfb6c` (`0xC0000005`).
  - **After (`g212-fix`, Build `#405`):** `V#15500`, `V#15501`, `V#15502` passed **3/3** (3,600 in-world frames, clean quit, `PASS (1 passed, 0 failed, 0 errors)`, 0 dumps); `s_look_around` `V#15498` passed (`11/11` shots, `2/2` saves, 0 console errors).
  - **Certified (`qa-live-rc7`, Build `#406`, `integration/qa-live` `91b602a3`, `pe_audit.ok: true`):** G-212 repro `V#15503` PASS, `s_look_around` `V#15504` PASS (`11/11` shots, `2/2` saves).
