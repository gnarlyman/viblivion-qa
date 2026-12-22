# G-104 — Light-list race while loading a save

| Field | Value |
|---|---|
| **ID** | `G-104` |
| **Domain** | Game Issue (`viblivion`) / Rendering / Shader |
| **Category / Title** | Save-load crash in `BSShaderLightingProperty::IsAttachedToLight` |
| **Status** | **Open PR** [#126](https://github.com/new-coke/viblivion/pull/126) (`d4e3657`). Keep the light-list lock enabled through save loading and exterior streaming. The detector saw 10/36 overlaps before the fix and 0/36 after. Crash rate unverified. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Found 2026-12-11 while running the in-engine repro scripts ([`H-187`](../H-187/README.md)). One plain (no shim) `Oblivion64.exe` crashed with an access violation (`0xC0000005`) while it loaded `weye.ess`, before any script ran. Twelve games were running at once. No other run crashed (about 150 loads that night, same builds).

- **Build:** `feat/console-repro` + `#88` + `#92` (`wt_repro_after`, `817ed84` plus the Repro commits). The crashing function is not touched by any of them.
- **Where:** module offset `0x6152da`, symbolized with `dbghelp` against the staged PDB to `src/BSShader/BSShaderLightingProperty.cpp:311`:

  ```cpp
  ShadowSceneLight* plight = pItem->m_element;
  float fTargetRange = ((NiLight*)apSSLight->GetLight())->GetSpecularColor().r;   // line 311
  ```

  `apSSLight->GetLight()` returned null (or a freed light) for the shadow light being attached. This happens while the save's cell attaches its lights.
- **Evidence:** Windows Application log event 1000 at `2026-12-11 01:07:54` for `E:\ViblivionQA\repro\runs\after_6_g89_60\Oblivion64.exe`. Fault offset `0x6152da`; `Harness.log` stops at `main menu up`; `obse.log` shows the load had started.

## Next Steps

- Check Retail `IsAttachedToLight` (`PC1.2.1 0x007ECC60`) for a null check on the target light that the port dropped.
- Look for a load-order race: a `ShadowSceneLight` attached before its `NiLight` is set, or used after its light is released. The crash happened under 12-way load, so timing may matter.
- Standalone repro: none yet. Loading `weye` repeatedly may show it.

## Cause and fix (2026-12-16)

### Second dump: V#10781 (build 215, `Oblivion64.exe.15960.dmp`)

- **Clone thread (crashed):** `BackgroundCloneThread::ThreadUpdate` → `QueuedReference::BackgroundClone` → `TESObjectREFR::Load3D` → `Clone3D` → `TESObjectLIGH::GenDynamic` → `ShadowSceneNode::AddLight` → `UpdateQueuedLight` → `ShadowSceneLight::AddObject` → `ParseObjectAddRadius` ×6 → `AddTriGeom` → `AttachLight` → `IsAttachedToLight+0x48`.
- **Main thread:** `TESSaveLoadGame::LoadGame` → `InitForms` → `IOManager::LoadQueuedPriority`, 96% of the way through the save load.
- **The fault:** `mov rsi,[r14]` with `r14 = kLights.m_pkHead = 0`. The material's light list reported at least one entry but had no head. At dump time the same list was valid, with 2 entries, ending in the light being attached, so another thread had changed it mid-read.
- **No lock held:** `bEnableSSNCrit = 0`, and `SSNCrit` was free.

### Race

- **Shared lock, used conditionally.** Two threads edit the per-material light lists:
  - the clone thread, through `TESObjectLIGH::GenDynamic` (`TESLight.cpp:918`)
  - the main thread, through `TES::AttachModel` (`TES.cpp:3306`, `3318`)
  
  Both take `SSNCrit` only when `ShadowSceneNode::bEnableSSNCrit` is set.
- **Save loads run unlocked.** Only `TES::LoadInterior` and `LeaveInterior` set the flag. A save load goes through `InitForms` without it, so both threads edit the lists unlocked.
- **Same in Retail.** Retail `IsAttachedToLight` `0x007ECC60` has the same count-then-head read, and Retail sets the flag at the same places. This is an original-engine race.
- **viblivion makes it more likely.** The main thread's `LoadQueuedPriority` wait was shortened from 50 ms to 1 ms (`91cf18d`), so the main thread attaches models more often while the clone thread works.
- **Not tied to #113.** `main` `04cedf5` has the same path, which fits the first G-104 crash happening without #113.

### Fix

- **Branch:** fork `fix/g104-ssncrit-saveload`, commit `c3e389a` (build 229).
- **Change:** under `#ifdef VIBLIVION`, `InitForms` sets `bEnableSSNCrit` while the save loads its models (`abForceLoadModels`), and restores the old value after `LoadQueuedPriority` has drained the clone queue. Interior loads already lock the same way. One file, +13 lines.

### Stress test

- **Setup:** `s_repro_idle_long`, save `weye`, `--shim --weather-sync`, 3 games at a time.
- **Detector:** a test-only build (not pushed) counts two threads inside `AttachLight` at once, with a 5 µs pause to widen the window.

| Build | Loads | Loads with an overlap | Crashes |
|---|---|---|---|
| base 232 (detector only) | 36 | **10/36** (34 events, all with the flag off) | 0 |
| fix 233 (fix + detector) | 36 (V#11077–V#11118) | **0/36** | 0 |
| `main` 164 | 30 (V#11011–V#11040) | n/a | 0 |

- **Race gone:** 10/36 against 0/36 (p ≈ 0.0007).
- **No slowdown:** mean run time was 15.1 s on the base and 15.2 s with the fix.
- **Crash rate: unverified.** The crash happens about once in 150 loads, so showing fewer crashes would need several hundred loads per side.
- **Not covered:** the same unlocked pattern during normal play, when a light is cloned while the main thread updates lighting. Retail has it too, and it was left alone.
- **Files:** `E:\ViblivionQA\scratch\g104\` (local).