# G-145: loading a save with an arrow stuck in a missing target crashes (x64)

- **Domain:** Game Issue (`viblivion`) / 64-bit / x64 (pointer half-written on load).
- **Status** — **Merged** [#128](https://github.com/new-coke/viblivion/pull/128) (`eac99b9`). Loading a stuck arrow after removing its target plugin crashed 5/5 times. All five fix runs loaded and exited cleanly.
- **Where:** `src/Oblivion/AI/ArrowProjectile.cpp:954-956`, `ArrowProjectile::LoadGame`.
  - `LoadNumericID((UInt32*)&ref, 4)` writes only the low 4 bytes of an 8-byte `TESObjectREFR*` local.
  - The high half keeps stack bytes (the arrow's saved rotation).
  - `InitLoadGame` only replaces the pointer when the saved ID is non-zero. A target that can't be mapped on load (its plugin is gone) leaves a non-null garbage pointer.
  - `FinishInitLoadGame` dereferences it at `ArrowProjectile.cpp:1035` (`ref->m_spData3D`).
  - On 32-bit Retail the whole pointer is the ID, so it is null and the load goes on.
- **Evidence (real plugin removed between save and load):**
  - Save made by run V#11196 (build 164 with `x64ArrowTarget.esp`): an arrow stuck in the plugin's actor `0B000800`.
  - Loaded without the plugin:

    | Build | Runs | Result |
    |---|---|---|
    | 164 (main `04cedf5`) | V#11197, V#11199 | access violation at `Oblivion64.exe+0x332d68` (`ArrowProjectile.cpp:1035`), `rcx=BDCA46B500000000` |
    | 238 (fix `d5513f8`) | V#11198, V#11200 | "Game Loaded", script done, exit 0 ([screenshot](fixed_b238_afterload.png)) |

  - Edited-save control: `x64arrowZ.ess`, with the target ID set to 0 by `repro/ess_zero_collidee.py`. Build 164 crashed in V#11185 and V#11189; build 238 loaded it in V#11186 and V#11190.
- **Repro files:** in [`repro/`](repro/).
  - `build_esp.py` writes the 384-byte test plugin: an actor reference in WarehouseLock that uses Aelwin's vanilla base NPC.
  - `plug_shoot.txt` shoots the actor and saves.
  - `arrow_z_load.txt` loads the save. Each run had `x64plug.ess` copied in under the name `x64arrowZ.ess`.
  - `vibqa_plugin_run.py` wraps `python -m vibqa` to point one run's Data folder at a mirror that holds the plugin. The harness has no extra-plugin support.
- **Not checked:** Retail with the plugin save.