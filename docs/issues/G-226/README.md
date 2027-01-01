# Crash on fast travel: an unused texture is deleted twice

| Field | Value |
| --- | --- |
| **Domain** | Game Issue (`viblivion`) / Threads, reference counts, textures |
| **Status** | **OPEN.** Crash seen once in a live career. Double free proven from the dump; the partner thread is inferred from the code, not proven. |
| **Crash** | `0xC0000374`, `ntdll.dll+0x117eb5`, build 417 (`b77785ea`), 2027-01-01 10:09 MST, AI session `vanilla_new_good_059` |
| **Dump** | `F:\ViblivionQA\dumps\kept\vanilla_new_good_059\Oblivion64.exe.33824.dmp` (full memory) |
| **Not G-208** | `vibqa crashes` names G-208 only because the address in `ntdll` is the same for every heap failure |

## What the dump shows

- Heap failure record of Windows: type 8, **block not busy** = freed a second time. Block `0x1E09D015750`, header byte `0x80` (free).
- The object is a `NiSourceTexture`, its vtable already back at `NiRefObject`.
- Exact stack (from the failure record):

| Function | Line |
| --- | --- |
| `NiRefObject` scalar deleting destructor | |
| `BSTexturePalette::PurgeUnusedEntryTextures` | `BSTexturePalette.cpp:199` |
| `BSTexturePalette::PurgeUnusedTextures` | `:256` |
| `TES::CleanUpUnusedTextures` | `TES.cpp:3090` |
| `TES::UpdateCurrentGridCell` ← `TES::LeaveInterior` | `:4259`, `:1397` |
| `PlayerCharacter::PositionPlayer` ← `FastTravel` ← `MapMenu::HandleTravelResult` | `PlayerCharacter.cpp:10741`, `:8044`, `MapMenu.cpp:2233` |

- No other thread still has the block on its stack at the moment of the crash.

## Likely cause (from the code)

1. `BSTexturePalette::GetTexture` (`BSTexturePalette.cpp:75-118`) copies the pointer into a local `NiPointer` under `AddCrit`, unlocks, and returns `spTex.GetPointer()`. The local reference is gone before the caller takes its own (`ModelLoader.cpp:6109`, `:6111`, `BSShaderManager.cpp:845`).
2. In that gap the palette holds the only reference. `PurgeUnusedEntryTextures` then sees count 2 (map + its own local), removes the entry and lets the count fall to 0.
3. The loading thread raises the count of the dying texture from 0 to 1 and lowers it to 0 again: the destructor runs a second time.

Same family as **S-46** (a dying object is taken up again, found by code reading only). This would be its first live case. The original game has the same order of steps.

## Direction for a fix

- Let the caller get its reference while `AddCrit` is held (return or fill a `NiPointer`), on all three call sites.

## Steps with the game only

None yet. The crash needs a texture to be looked up by a loading thread in the same moment in which a fast travel cleans up. Situation: on foot out of Vahtacen, then fast travel to Weye after hours of play in one process.

## Dump Forensics (Full Memory Proof)

Across all 30 `OblivionGate01.nif` `NiFlipController` vortex textures in `Oblivion64.exe.33824.dmp` (2.47 GB full dump, ~8 hours / `1,732,808` frames in one process):

- `gateVortex001.dds` (`0x1E09D015750`, `pEntryHash` bucket `986`) entered `BSTexturePalette::PurgeUnusedEntryTextures` (`BSTexturePalette.cpp:199`) **already freed** (`m_uiRefCount == 0`, LFH header `0x80`, degraded vptr `NiRefObject::vftable` `+0x97B850`, unlinked from `NiTexture::ms_pkHead`) while still linked in `pEntryHash` bucket `986` (`-1` stolen refcount).
- `gateVortex030.dds` (`0x1E09D017400`, `pEntryHash` bucket `441`) had `m_uiRefCount == 2` despite having **only 1 live `NiPointer` owner in the entire 2.47 GB dump** (`pEntryHash` bucket `441`; all 16 `NiFlipController` arrays were already freed `0x80`, leaving only 1 raw `NiDX9SourceTextureData::m_pkTexture` and 5 `NiTexture` list links) (`+1` leaked refcount).
- `gateVortex002..029` all had `m_uiRefCount == 1` (`gateVortex003..029` purged cleanly; `gateVortex002` sat in bucket `1002 > 986`).

## Confirmed Root Causes (4 Coupled Races, with S-46)

1. **`BackgroundCloneThread` off-main-thread `Set3DSimple` + animation step (`ModelLoader.cpp:1443`, `TESObjectREFR.cpp:3625-3667`):** `QueuedReference::BackgroundClone()` called `TESObjectREFR::Load3D()`, which attached `m_spData3D` off the main thread *before* `InitAnimation()` and `RestoreSavedAnimationData(this)` stepped closed Oblivion Gates' `"Unequip"` sequence (`gateVortex001.dds` -> `gateVortex030.dds`), letting `MainThread` (`TESObjectCELL::RunAnimations`, `TESObjectDOOR::DestroyOblivionGate`) concurrently mutate the same `NiFlipController` / `NiTexturingProperty::Map::m_spTexture`.
2. **`NiPointer<T>::operator=` `DecRefCount`-before-store + post-store `m_pObject->IncRefCount()` (`NiSmartPointer.h:48-59, 82-93`, plus 4 explicit `NiPointer<QueuedReference>::operator=` specializations and `MapShader.cpp` `AssignTextureRef`):** Decrementing the old object before updating `m_pObject` and then incrementing `this->m_pObject` allowed concurrent `-1` / `+1` refcount theft and leak (and single-threaded transitive self-destruction UAF).
3. **`BSTexturePalette::GetTexture` raw-pointer return & unlocked `RemoveTexture` (`BSTexturePalette.cpp:75-118, 121-151`):** `GetTexture` released its local `NiPointer` and `AddCrit` before returning raw `NiTexture*`; `RemoveTexture(const char*)` mutated `pEntryHash` / `pTextureList` without `AddCrit`.
4. **`RenderThread` `ParkDelete` `0 -> 1` resurrection & unsynchronized texture purges (`Main.cpp:891-907, 949-984, 6780-6806`, `Interface.cpp:1788`, `Tile.cpp:962`, `TESScriptFunctions.cpp:1337`):** `g_kRtParked` held objects at `m_uiRefCount == 0` while `RenderThread` could still bind/drop `NiTexture*`; `RenderThreadTouch` returned early when `!g_bRtBusy`; `Tile::UpdateAll` could purge textures on `RenderThread`; and `ReloadFileTextures` / `ToggleSkyFunction` / `SetFirstChanceTextureRelease` lacked `RenderThread` / `IOManager` sync.

## Fix & PR

- **Branch / Commit:** `fix/g226-texture-palette-refcount-race` @ `6b43531f9c8d81214706ef8bcfe11d568c2a6bb8` (31 files, all `#ifdef VIBLIVION`, CRLF-clean).
- **Fork PR:** [gnarlyman/viblivion#125](https://github.com/gnarlyman/viblivion/pull/125) (`stack:threading-render`, `11 of 11`, base `#112` `fix/g210-pathgrid-static-shutdown`).
- **Summary of Changes:** Added atomic `NiRefObject::TryIncRefCount()` and inc-new / `InterlockedExchangePointer` / dec-old across `NiPointer::operator=`, 4 `QueuedReference` specializations, and `AssignTextureRef`; added `GetTexturePtr()` under `AddCrit`, locked `RemoveTexture(const char*)`, null-guarded purge loops, and migrated PC 1.2.1 callers; added `NiPointer<NiAVObject> TESObjectREFR::Load3DBackground()` / `Load3DImpl(bool)` deferring `Set3DSimple`, `SetLowestProcessToMiddleLow`, `InitAnimation`, and `RestoreSavedAnimationData` to `MainThread` in `TES::AttachModel`; added `IsRenderThread()`, `ParkDelete` sentinel `+1` refcount drained in `RenderThreadSync()`, full `RenderThreadTouch` flush when `!g_bRtBusy`, `ReloadFileTextures` sync (`RenderThreadTouch` + `IOManager::PauseIfNotInIOManagerThread` + `TryIncRefCount()`), `RenderThreadTouch` in `SetFirstChanceTextureRelease` / `ToggleSkyFunction`, and `!IsRenderThread()` guard in `Tile::UpdateAll`.
- **Integration note (`integration/qa-live`):** When merging with `stack:obse`, keep `#73` Blockhead's `OBSEHooks::BlockheadGetBodyEGTPath` line directly above `GetTexturePtr` in `TESRace.cpp`, and switch `#74`'s `acGlyph` lookup in `TileImage.cpp` to `GetTexturePtr`.

## Standalone Repro (`Oblivion64.exe --guard-heap 1`)

Timing-dependent multi-thread lifetime race (short 45s Before runs `V#15557`/`V#15558` on Build `#417` did not fault deterministically; live crash proven by `Oblivion64.exe.33824.dmp`). On Build `#419`, completes cleanly under `--guard-heap 1`:

<details>
<summary>Repro script: <code>repro_g226_s46_palette_race.txt</code></summary>

```text
@repro G-226 S-46 texture palette and ToggleSky race stress
@fps off
tgm
tai
coc WeyeExterior
@wait 2s
player.SetAngle X -35
@ref g1 = player.PlaceAtMe 00091C9C 1 450 0
@ref g2 = player.PlaceAtMe 00091C9C 1 650 0
@wait 2s
save g226_s46_a
ts
ts
pcb
(repeat 20x ts/ts/pcb; coc Vahtacen; pcb; load g226_s46_a; repeat 10x ts/ts/pcb; coc Vahtacen; pcb; coc WeyeExterior; repeat 20x ts/ts/pcb)
@wait 1s
@expect player.GetAV Health > 0
@echo G-226 S-46 stress PASS
```

</details>

## Verification (Build `#419` `g226-verify`)

- `toolchain\build_x64.py --link`: exit `0`; `vibqa pe-audit`: `ok: true` (`10/10` runtime DLLs).
- `V#15559` (`s_look_around`, `--shim --weather-sync`): `exit_code=0`, `clean_quit=true`, `11/11` shots, `2/2` saves, `0` errors (`avg_fps=60.0`).
- `V#15560` (`s_repro_idle_long` + `repro_s46_togglesky.txt`, `--shim --guard-heap 1`): `PASS`, `1,622` frames, `exit_code=0`, `0` errors.
- `V#15561` (`s_repro_idle_long` + `repro_g226_s46_palette_race.txt`, `--shim --guard-heap 1`): `PASS`, `2,822` frames, `exit_code=0`, `0` errors.
- Bonus untracked bug surfaced during Build `#417` guard-heap test `V#15556` (`Oblivion64.exe+0x5551af` `NiStepBoolKey::Interpolate` OOB read) filed separately.
