## Summary
In `PlayerCharacter::FastTravel` (`PlayerCharacter.cpp:7909`), `Creature* pHorsetoBring = this->pLastRiddenHorse;` is cached on the stack **before** lines `:7922-7923` null `this->pLastRiddenHorse` when `IsDead(false) || GetDisabled() || GetDelete()`, and is then held unvalidated across the multi-hour `while (iSleepTime > 0)` simulation loop (`:7980-7999`, including `g_processManager.ChangeProcessLevelTempList()`). Consequently: (1) if the horse is freed during simulated travel hours (`FADE_OUT_DELETE` / summoned or temp-list eviction), stack-local `pHorsetoBring` cannot be scrubbed by `ReferDestructorNullOut` and triggers a `0xC0000005` UAF at `:8007` (`pHorsetoBring->GetSpace()`); (2) even when not freed, dead/disabled/deleted horses bypass `:7922-7923` and are teleported to the destination.

## Standalone Repro (`Oblivion64.exe`)
1. Launch `Oblivion64.exe --guard-heap 1` outdoors with two distant discovered exterior map markers.
2. Spawn/mount/dismount a horse; for deterministic guard-bypass verification `kill` or `disable` it (for heap UAF verification trigger `FADE_OUT_DELETE` / temp-actor deletion pending `ChangeProcessLevelTempList()`).
3. Fast-travel across Cyrodiil (`iSleepTime >= 10`) -> UAF crash at `PlayerCharacter.cpp:8007` (when freed) or dead/disabled horse teleported to destination.

## Fix Direction
Eliminate the pre-loop `pHorsetoBring` snapshot (or re-fetch `pHorsetoBring = this->pLastRiddenHorse` **after** the `while (iSleepTime > 0)` simulation loop and re-check `!IsDead(false) && !GetDisabled() && !GetDelete()` before `:8007`).

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-02` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
