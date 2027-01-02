# {ID}: AI-1090 follower filter suppresses active escort in `guides.now` (stale `ExtraFollower` leaves Modryn Oreyn in Arpenia)

**Class:** AI Play / Shim Issue (`viblivion-qa`) — **NOT a Game Issue (`viblivion`)**. `raw_incident #693` was auto-tagged `engine_bug`, which is ruled out by stock `Oblivion.esm` data.

## Summary
In `vanilla_new_good_065` (`raw_incident #693`), Brienne spoke to Modryn Oreyn (`00023510`) in **Arpenia** (`0002C56F`) at `FGD05Oreyn` stage 50 while carrying Blackheart's Ring (`0002C633`). Oreyn greeted her with `"Azani Blackheart is dead, and our brothers avenged."` (`INFO 0x0002C58E`, no cell check) and offered neither `"Azani Blackheart"` nor `"Blackheart's Ring"`.

That is stock vanilla quest gating:
- `AzaniBlackheartTOPIC` `INFO 0x0002C58B` (the only stage-50 line that sets stage 60 and unlocks `BlackheartsRing` `INFO 0x0002C5B5`) requires `GetInCell(Atatar / 0x0002C5C2) == 1`.
- `FGD05ModrynEscort` (`0x0002C60C`) only runs at `GetStage FGD05Oreyn == 40`, and `FGD05ModrynAtatarFollow` (`0x0003FD6A`) requires `GetInCell(Atatar) == 1`.
- Once Brienne reached Atatar alone and killed Azani Blackheart (`FGD05OreynScript` sets stage 50), no package in `Oblivion.esm` brings Oreyn from Arpenia to Atatar.

## Timeline (`vanilla_new_good_064` -> `065`)
- `064` `ev[822]` (`t=00:54:36`): In `Arpenia` (`0002C56F`), selecting `"What do we do now?"` moves `FGD05Oreyn` from stage 35 (`FGD05ModrynFollow`, `PTYPE_FOLLOW = 1`) to stage 40 (`FGD05ModrynEscort`, `PTYPE_ESCORT = 2`).
- `064` `ev[823]` (`t=00:54:39`): After `Goodbye`, `goes_with_you` still lists Modryn Oreyn (`00023510`, `dist: 121`).
- `064` `ev[824]` (`t=00:54:45`): `wait 5000` finishes; Oreyn has moved out on `FGD05ModrynEscort` to `dist: 507` (just past his 500-unit `MiddleHighProcess::ProcessEscort` wait radius) and is waiting for Brienne, yet `goes_with_you` still lists him (`"follows": 1`).
- `064` `ev[825]–[826]`: `onward._guided` returns `None`, so `pilot.py` runs `travel "Atatar" on_foot=True` instead of `follow 00023510`.
- `064` `ev[827]`: Activating `Stone Door to Blackwood` triggers `TESObjectDOOR::PlayerPullFollower`, which removes Oreyn from `ExtraFollower` without pulling him through the door.
- `064` `ev[878]–[880]`: Brienne kills Azani Blackheart (`000372FF`) in `Atatar Loria` (`00002907`), advancing `FGD05Oreyn` to stage 50, and loots Blackheart's Ring.
- `065` `ev[0]–[24]`: Returning to Arpenia yields stage-50 greeting only; `ask 00023510 "Blackheart's Ring"`, `"Azani Blackheart"`, and `"What do we do now?"` all return `no_topics`.

## Root Cause
1. **`AI-1090` (`#384`) workaround in `src/vibqa/play/guides.py:96`:** `guides.now()` added `r["ref"] not in companions.followers(obs)` instead of implementing `GetInCell` (`function 67`) EditorID prefix matching in `guides.holds()`, assuming an escorting NPC immediately leaves `pPlayer`'s `ExtraFollower` list.
2. **Stale `ExtraFollower` in vanilla Oblivion (`PackageList.cpp:217`, `TESObjectDOOR.cpp:1084`):** `pPlayer`'s `ExtraFollower` list is not pruned when an actor transitions `PTYPE_FOLLOW` (`1`) -> `PTYPE_DIALOGUE` interrupt -> `PTYPE_ESCORT` (`2`) inside the same cell; it is only pruned when the player activates a load door (`TESObjectDOOR::PlayerPullFollower`) or rests.
3. **Raw `ExtraFollower` telemetry in `tools/vib_shim/vib_sdl2_shim.cpp:4838`:** `ReadFollowers` emits `"follows": 1` straight from `ExtraFollower` without verifying the actor's active package type (`cPackType == 1 || 7`).

Because all three align right after the stage 35 -> 40 conversation in Arpenia, `guides.now()` filters out the active escort (`00023510`), breaking `AI-908`.

## Recommended Fix
- Implement `GetInCell` (`function 67`) EditorID prefix matching (`cell_edid.casefold().startswith(target_edid.casefold())`) in `src/vibqa/play/guides.py` (`holds()`) so `AI-1090` works across `Atatar*` sub-cells (`Atatar Haelia Dagon`, `Atatar Haelia Anga`, `Atatar Loria`) without relying on `r["ref"] not in companions.followers(obs)` to suppress active escorts.
- Optionally filter `ReadFollowers` in `tools/vib_shim/vib_sdl2_shim.cpp` by active package type (`1` / `7`) so stale `ExtraFollower` entries do not report `"follows": 1` after dialogue switches an actor to `PTYPE_ESCORT`.

## Related
- `raw_incident #693`
- `AI-908` (escort lead logic, `src/vibqa/play/guides.py`)
- `AI-1090` (`#384`, `Atatar*` follower exclusion workaround)

Merged as #555: `GetInCell` now means all cells whose editor names begin like the one in the condition (5 for Atatar), read from the game data; the exclusion of followers is gone. Not seen live yet. Brienne's own run of this quest stays shut: at stage 50 no package brings Oreyn to Atatar. The shim's `"follows": 1` for somebody who already leads is unchanged.
