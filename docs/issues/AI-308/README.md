# AI-308: Anvil chapel altars never worked: desecrated by Knights of the Nine, and the agent could not tell

- **Domain:** AI Play / senses (shim `nearby` flag, `go_to` refusal). The game behaviour itself is a **Non-Issue** (vanilla Knights.esp).
- **Status:** **Fixed in harness, verified live** (`20261219_112026_a0a3`). Root cause found 2026-12-19 11:20; see "Root cause" at the end. The reach theory below was wrong.
- **Seen in:** Haiku v17cg `20261219_102530_8513`, build 135, Anvil Chapel of Dibella, t453-t597. It was trying to cure Wither, Helljoint and Witbane.

## What happened

- Haiku went to the Altars of the Nine, Talos, Zenithar, Mara, Kynareth, Stendarr and Dibella. Activation "completed" with no menu, the diseases stayed, and the AI-284 inert guard refused 3 further tries.
- Every altar script (read from `Oblivion.esm`) shows a MessageBox on any activation: a blessing, a refusal for crimes, or "already blessed". The Altar of the Nine cures afflictions ("Rejoice! Through faith, your afflictions are banished!"). No message at all means the script never ran.
- Failure frame: the crosshair is on the octagon rim, 80° down, with no hand icon or name label.

  ![fail](fail_rim_no_prompt.png)

- The one success (`20261218_170516_83a8` t1186) stood about 70 units from the altar's center, with the crosshair on the bowl, the hand icon and "Altar of the Nine" showing:

  ![ok](ok_bowl_prompt.png) ![rejoice](ok_rejoice.png)

- Geometry: go_to stops at `ARRIVE_DIST = 110` xy. Haiku stood about 100 xy from the center, and the bowl was about 123 units below the eye, so about 169 units from the eye, beyond the game's 150-unit activate pick (`InterfaceManager` pick). The aim fell back to `SWEEP_PITCHES` and landed on the rim.
- The shim's `target` (from `InterfaceManager::pActivateRef`) still named the altar there, but activate had no effect. Treat a missing HUD prompt as the stronger signal. Why the two disagree is not yet known.

## Fix

- `low_fixture_reach(obs, ent)`: for an `ACTI` below eye level, go_to walks in until the xy distance satisfies eye-to-center ≤ `PICK_DIST - 8` (at least 45 units). For the Anvil altar this is about 71 units, matching the success.
- If the walk stalls against the fixture's own body within `ARRIVE_DIST`, it aims from there instead of starting the unstuck ladder.

## Verification

- `tests/test_play_vision.py::test_a_low_activator_is_approached_within_reach_of_its_center`. Full suite: 2659 passed; ruff clean.

## Correction (2026-12-19 10:50)

The reach theory does not explain the failures:

- `20261219_102530_8513` t622-t623: Altar of the Nine from 67 units at a 73° pitch, the same geometry as the 12-18 success (66 units, 74°). No message; the success opened its MessageBox within 1 frame.
- `20261219_104003_3f79` (with the reach fix) t24-t26: Altar of Kynareth at 71 units with the crosshair on the bowl (frame `t0023.png`). The HUD shows no hand icon or name, and there is no message.
- Since 08:00 on 2026-12-19, all 38 chapel-altar activations had no effect. All are in Haiku's Anvil chapel lineage, and no other scripted activator was tried in that window. Doors, beds and NPC Feed worked in the same period.

Every altar script runs `MessageBox` on any path where the player activates it. No message means either the game never activated the altar (its pick did not find it, although the shim's `pActivateRef` read names it), or the script ran the non-player branch.

Open causes, not yet separated:

1. The shim rebuilt at about 08:00 (AI-294 `sit_sleep` read). It only reads memory, but it is the one change since the success.
2. A state in this save lineage (`20261219_090653_265b` → `095957_45b0` → `102530_8513` → `104003_3f79`).
3. A game issue with this chapel's altars.

Next experiment: load `20261219_104003_3f79`'s latest node at the altar and use the console (`prid 6C404`, then `activate player`) to force the script; repeat with the pre-08:00 shim backup (`vib_sdl2_shim.dll.bak_pre_sit_sleep`); then try the same save on Retail.

The reach change stays: it is harmless and keeps the bowl inside the 150-unit pick.
## Root cause (2026-12-19 11:20)

Console lab runs (`--lab --allow-console`, mock `fixed_list`, build 135), each forcing the altar's OnActivate with `prid <ref>` and `activate player 1`. Plain `activate player` does not run OnActivate, so it is no test.

| Save | Altar | Shim | Result | Session |
|---|---|---|---|---|
| `20261219_102530_8513_t01158` (Haiku) | Anvil Kynareth `6C404` | current | no message | `20261219_105648_1898` |
| same | same, `activate player` | pre-08:00 backup | no message | `20261219_105205_5223` |
| `20261218_170516_83a8_t01105` | Skingrad Julianos `14ED4` | current | "Make a pilgrimage…" | `20261219_105529_efbe` |
| `20261218_170516_83a8_t01105`, `player.moveto 6c404` | Anvil Kynareth | current | no message | `20261219_110019_f977` |
| `NG_models_terra_01_t00020` (tutorial), `moveto 6c404` | Anvil Kynareth | current | "Make a pilgrimage…" | `20261219_110240_5853` |
| `20261218_170516_83a8_t01237` (after a Skingrad chapel visit), `coc` | Skingrad Julianos | current | "Make a pilgrimage…" | `20261219_110939_e191` |

So neither the shim, the aim nor a save round trip is involved. The Anvil chapel fails in every save after a point in the lineage. A bisect over the 2589-node save chain (forced Anvil test at each probe) gives:

- last good: `NG_models_terra_01_t01952`
- first bad: `NG_models_terra_01_t02259`, saved after the tutorial's last dialogue (`0001E724` stages 10, 20), just before the sewer exit.

`Knights.esp` (installed with the game) explains it:

- quest `NDPilgrim` (`0x01002D41`) enables `NDAnvilDesecrationMarker` (the blood and bodies in the chapel), sets `ND00.AnvilChapelDesecrated` to 1 and runs `AnvilAltar*.setdestroyed 1` on all ten Anvil altars;
- quest `ND10` (`0x01002D37`) later sets them back with `setdestroyed 0`, and does the same for the Bravil chapel, which is desecrated during the questline.

`TESForm::SetDestroyed` sets form flag `0x2000`; a destroyed reference gets no activate prompt and its OnActivate does not run. That matches every failure, including the HUD without a hand icon. The shim's `pActivateRef` still named the altar, which is why `target` looked fine.

## Fix

- Shim: `nearby` entries carry `"destroyed":1` when form flag `0x2000` is set (`NearbyAddCell`). Installed in `E:\ViblivionQA\shims\play_wheel2\` (previous DLL kept as `vib_sdl2_shim.dll.bak_pre_destroyed`).
- `protocol.nearby_raw` / `nearby_of`: non-actor rows show `destroyed: true`.
- `PlaySession._destroyed_ref`: `go_to` to a destroyed reference is refused with a hint to use another town's chapel.
- `care.DISEASE_CURE`: the chapel's main altar cures; side altars bless only after a wayshrine pilgrimage; destroyed altars cannot be used.
- Lab console allows `prid`, `activate player [1]`, `player.moveto <ref>` and `coc <EditorID>` for this kind of experiment.

## Verification

- `tests/test_play_care.py::test_a_destroyed_altar_is_shown_and_not_walked_to`. Full suite passed; ruff clean.
- Live: `20261219_112026_a0a3` from Haiku's save in the Anvil chapel. `nearby` lists the Altars of Kynareth, Mara, Julianos and Zenithar as `destroyed`, and `go_to 0006C404` is refused with the hint.
