# AI-294: nothing said which people were asleep, so a vampire could not find someone to feed on

- **Domain:** AI Play / senses (QA Shim `tools/vib_shim/vib_sdl2_shim.cpp`, `src/vibqa/play/symbols.py`, `protocol.py`, `vision.py`, `care.py`)
- **Status:** Shim and harness fix in place; live check pending.
- **Seen in:** DeepSeek v15cr, `20261219_062656_bb4a`, model turns 291-607 (build 135, goal `kvatch_gear`).

## What happened

- DeepSeek is a vampire at the highest stage, so people refuse dialogue. The Anvil Fighters Guild porter would not repair its gear.
- Feeding lowers the stage, but it needs a sleeping target, and the observation had no sleep state. DeepSeek went from room to room in the guild with `survey "sleeping"`, which matched nothing.
- It tried sneak-activating Wilbur and got the pickpocket menu, meaning he was awake.
- About 300 turns passed with no gain before it gave up and went back to repairs it could not get.

## Fix

- The PDB gives these values, all optional, used only with senses 3:
  - `MobileObject::pCurrentProcess` (Actor+136, already used for the player);
  - `MiddleHighProcess::cSitSleepState` (+489);
  - the `MiddleHighProcess` and `HighProcess` vtables.
- For each nearby actor, the shim reads the process vtable. Only when it is middle-high or high does it read the state byte; a low process is smaller than that offset. It then emits `sit_sleep`.
- `SIT_SLEEP_STATE` (`TESShared/Defines.h`) gives 9 for `IS_SLEEPING` and 4 for `IS_SITTING`. `protocol.rest_state` turns these into `asleep` / `sitting` on nearby rows and survey hits.
- `survey "sleeping"` (also `asleep`, `sleeper`) lists only live actors that are asleep.
- `care.vampirism` adds a `feeding` line: find someone asleep, sneak, activate, choose Feed.

## Verification

- `tests/test_play_care.py::test_a_sleeping_person_is_marked_asleep_and_found_by_survey`.
- Shim rebuilt (`vibqa build-shim`) and installed into the WebUI play shim path `E:\ViblivionQA\shims\play_wheel2\vib_sdl2_shim.dll` (sha256 `ea3312a1…`). The old DLL is kept as `.bak_pre_sit_sleep`.
- Live, DeepSeek v15ct (`20261219_071747_bd7e`): the first observations carry `sit_sleep` 0 (8 rows) and 4 (2 seated people). Still to see: 9 on a sleeper at night.

- **Verified live:** DeepSeek v15ct (20261219_071747_bd7e) read 427 sleeper rows (sit_sleep 9). It found sleeping patrons with `survey "sleeping"` in The Count's Arms, left the locked private rooms alone, fed, and Vampirism dropped from 100 to 50 by model turn 284.
