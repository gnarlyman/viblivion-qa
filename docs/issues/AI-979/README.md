**Classification:** **AI Play Issue (`AI-*` in `viblivion-qa`)** — **NOT** a `viblivion` C++ engine bug (`0` divergence from Retail `1.2.0416`).
**Related:** `AI-978` (pre-key `locked_door` pathing & world-placed key discovery), `raw_incident #120`, `raw_incident #121`, session `batch1_neutral_168` (`Vitharn Keep` `0x00010343`, door `0x00053025`).

## Summary

After Veyra acquired the `Vitharn Armory Key` (`0x00052252`), the engine unlocked and opened `SE32ArmoryDoorRef` (`0x00053025`) normally twice. Both times Veyra entered without sneaking, so Bat gro-Orkul's Ghost (`0x00012D21`) ran his vanilla `SE32` ejection spell—teleporting her outside and re-locking the door. `told.note` (`src/vibqa/play/told.py:345-391`) mistakenly recorded the `"Door opened with Vitharn Armory Key."` confirmation popup (`sOpenWithKey`) as a door refusal twice, causing `told.refusal` to short-circuit every later `activate` in Python (`steps=0, frames=0`) with `says_the_same`.

## Evidence (`batch1_neutral_168`, `chapters/000001/turns.jsonl`)

- **`mturn=2092`:** Picked up `Vitharn Armory Key` (`0x00052252`, placed ref `0x00095269`).
- **`mturn=2257` (decision `98`) & `mturn=2311` (decision `105`):** `activate` on `0x00053025` ran `TESObjectDOOR::Activate` (`TESObjectDOOR.cpp:740-750`): cleared lock (`locked: 1 -> 0`), displayed MessageMenu `1001` (`"Door opened with Vitharn Armory Key."`), and after clicking `"Ok"` (`mturn=2259`, `2313`) opened the door (`open_state: 3 -> 2 -> 1, locked: 0`).
- **`mturn=2263..2275` & `mturn=2316..2322`:** Veyra walked inside without sneaking (`[-8099.7, -4864.7]` toward Bat; `[-7986.9, -4676.7]` toward `Althel's Arrows` `0x00012D23` at `(-7968.6, -4961.2, 47.2)`, `116.0` units from Bat). At `mturn=2275` and `mturn=2322`, she was teleported out to `(-8063.1, -5394.2)` / `(-8063.1, -5322.4)` and `0x00053025` was re-closed and re-locked (`open_state: 4 -> 3, locked: 1, lock_level: 50`).
- **`mturn=2380, 2387, 2395, 2798, 3166, 3171, 3275`:** Every subsequent `activate` on `0x00053025` was short-circuited in Python (`compiled=None, steps=0, frames=0`) by `told.refusal`, returning `{"outcome": "says_the_same", "said": "Door opened with Vitharn Armory Key."}` while `obs.target` showed `lock_prompt: "Hard"`. Seeing that contradiction, the planner filed `engine_bug` (`raw_incident #120`) and `harness_or_ai_bug` (`raw_incident #121`).

## Vanilla `Oblivion.esm` Mechanics

- **`SE32ArmoryDoorRef` (`0x00053025`, base `0x00040130` `Metal Door`):** `XLOC` key `0x00052252` (`Vitharn Armory Key`), owned by `0x000120DB`.
- **`SE32BatGroOrkulScript` (`0x00013315`):** While `SE32ArmoryDoorRef.GetLocked == 0`, sets `AllowWander = 1` (disabling normal conversation: `OnActivate` executes `AddScriptPackage SE32FindPC` + `Say Hello`). Whenever `GetDetectionLevel Player == 3` and `GetDistance Player < 512`, casts `SE32BatGroOrkulSpell` on the player.
- **`SE32BatGroOrkulSpellScript` (`0x00081A57`):** Calls `SE32ArmoryDoorRef.SetOpenState 0`, `SE32ArmoryDoorRef.Lock 1` (Hard lock `50`), resets `SpellCast`, moves Bat to `SE32BatReturnMarker`, and calls `MoveTo SE32PlayerDestination`.
- **`SE32ArrowSteelRef` (`0x00012D23`):** Located at `(-7968.6, -4961.2, 47.2)`, `116.0` units from Bat (`(-8049.3, -5044.6)`).

## Fix Guidance (`viblivion-qa`, e.g. `qa-claude-1`)

1. **`src/vibqa/play/told.py` (`note` / `refusal`):** Do not record `sOpenWithKey` key-unlock confirmation popups (`"Door opened with ..."`, or activations where `locked` cleared / `open_state` opened) as door refusals in `world_memory(session).said`, and/or clear `said[ref]` when a door transitions open or re-locks.
2. **`src/vibqa/play/walkthroughs/quests/shivering_isles.json` (`Ghosts of Vitharn` `120DA`, stages `[70, 95]`) / stealth handling:** Note that once `00053025` is unlocked (`AllowWander == 1`), Bat gro-Orkul's Ghost cannot be talked to and casts an ejection spell that teleports the player out and re-locks the door whenever he detects the player within `512` units—sneak or use invisibility before entering the unlocked armory to take `Althel's Arrows` (`00012D23`) unseen (or talk to Bat *before* unlocking the door).
