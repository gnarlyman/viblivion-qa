# PlaySession._inert_activation locks out quest-gated activators after pre-stage-advance tries

**Classification:** Harness / AI Play Issue (`viblivion-qa`) — **Not a game bug**. Promotes raw incidents `#191` and `#192`.

## What happened (`batch1_neutral_182`, `Priory Undercroft` `0x01001C58`)
- In `Knights.esp`, `Cuirass of the Crusader` (`ref 0x01001C85`, `base 0x01000E6E`, `ACTI`) runs `ND02ActArmorCuirassSCRIPT` (`0x01000D71`), whose `OnActivate` checks `if ( GetStage ND02 == 50 )` before granting the cuirass, setting `ND02` stage `60`, and disabling `0x01001C85`.
- After Veyra defeated Sir Amiel (`mt=42`), `ND02`'s battle script runs a `GhostResurrectTimer` + `LightTimer = 6`s teardown sequence before disabling the barriers and calling `setStage ND02 50`.
- During that teardown (`mt=45, 46, 47`), Veyra activated `0x01001C85` three times while `ND02` (`01002D3F`) was still at `stage: 30` — legitimately doing nothing.
- On `mt=48` (`listen`) -> `mt=49` (`menu_select 0`), `01002D3F` advanced `stage: 30 -> 50` (`"I've defeated the ghostly guardians of the Cuirass of the Crusader. I can now claim it for my own."`).
- On `mt=52`, Veyra stood directly in front of `0x01001C85` and issued `{"type": "activate"}`, which `PlaySession._inert_activation` (`src/vibqa/play/session.py:4171-4236`) refused (`frames: 0`, key never sent to `Oblivion64.exe`) because it counted the 3 pre-stage-50 tries without resetting when quest state moved on.
- Obeying the refusal (`"Trying again will not help"`), `PlannerMind` forbade re-activating `0x01001C85`, misattributed the missing cuirass to the decorative `Armor Stand` prop (`0x01001C70`, TES4 `destroyed: 1`), filed false `engine_bug` alerts (`#191` at `mt=60`, `#192` at `mt=72`/`81`), and deferred `Priory of the Nine`.

## Fix
Update `PlaySession._inert_activation` in `src/vibqa/play/session.py` so prior inert activation tries recorded under an older quest state are excluded once a quest advances stage/completion or (when `active_quests_complete` was true) a new quest starts. Keep a HUD-only fallback (`V3.quest_notice` / `V3.quest_popup`) when `active_quests` is absent.

`play/session.py` is not in `checkpoints._CHECKED_BY` or `_CHECKED_PART`, so no career history re-read is triggered.
