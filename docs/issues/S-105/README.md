# S-105: `MenuTopicManager::FillTopicList` Stores Rumors `MenuTopic*` in `ExtraInfoGeneralTopic` Then Immediately Frees It

| Field | Value |
|---|---|
| **ID** | `S-105` |
| **Domain** | Game Issue (`viblivion`) / `UI / Menu / Input` |
| **Rule / Axes** | `PB-001` (`RAW_PTR_LIFETIME`, `TEARDOWN_ORDER`, `SAVELOAD_SYMMETRY`) |
| **Severity** | `HIGH` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#144)_STILL_PRESENT` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`ExtraInfoGeneralTopic::pInfoGen` is the sole owner of a speaker's cached Rumors (`0x000000D7`) `MenuTopic*`. In `MenuTopicManager::FillTopicList` (`src/Oblivion/Dialogue/MenuTopic.cpp:458-466`), `SetInfoGeneralTopic(pMenuTopic)` attaches `pMenuTopic` to `pSpeaker->m_Extra` **before** checking `pMenuTopic->FirstResponse()`. When a matching non-`SayOnce` Rumors `TESTopicInfo` yields an empty `lResponses` list (`FirstResponse() == false`), line 466 immediately executes `delete pMenuTopic`, leaving `ExtraInfoGeneralTopic::pInfoGen` dangling on `pSpeaker`.

## Chronological Witness (`T0..T4`)
- **T0** (`src/Oblivion/Dialogue/MenuTopic.cpp:445-456`): Rumors topic `0xD7` matches a non-`SayOnce` `TESTopicInfo*` with empty responses (`bStore = true`, `bAdd = true`).
- **T1** (`src/Oblivion/Dialogue/MenuTopic.cpp:459-460`): `pMenuTopic = new MenuTopic(...)` allocates `MenuTopic` with `bGeneralTopic = true` and `lResponses.m_item == 0`.
- **T2** (`src/Oblivion/Dialogue/MenuTopic.cpp:461-462`): `SetInfoGeneralTopic(pMenuTopic)` stores `pMenuTopic` in `pSpeaker`'s `ExtraInfoGeneralTopic`.
- **T3** (`src/Oblivion/Dialogue/MenuTopic.cpp:463-466`): `pMenuTopic->FirstResponse()` returns `false`; line 466 executes `delete pMenuTopic` without removing `EXTRA_INFO_GENERAL_TOPIC`.
- **T4** (`src/TESShared/ExtraDataList.cpp:701, 1173, 6166`, `src/TESShared/ExtraDataObjects.cpp:210-216`): Saving, reopening dialogue with `pSpeaker`, or tearing down `ExtraInfoGeneralTopic` reads/writes/double-frees the unmapped `MenuTopic` allocation (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `.esp` defining a matching non-`SayOnce` `INFO` under `0x000000D7` with zero response subrecords.
- **Steps:** Launch `Oblivion64.exe`, talk to any rumor-capable NPC once, close dialogue, and run `save s_rumor_uaf` (or talk to the NPC a second time).
- **Oracle:** Confirm `0xC0000005` AV at `ExtraDataList.cpp:701` / `:6166` / `ExtraDataObjects.cpp:210`; falsified if `FirstResponse()` cannot return `false` and `save` + dialogue reopen + `load` succeed cleanly.

## Proposed Fix & Ripple Surface
- Only call `SetInfoGeneralTopic(pMenuTopic)` inside the `if (bAdd && pMenuTopic->FirstResponse() && !lTopics.IsInList(pMenuTopic))` branch after ownership transfer is confirmed.
- Fix `ExtraDataList::SetInfoGeneralTopic` (`ExtraDataList.cpp:6148-6155`) to delete any displaced `pextra->pInfoGen` (or remove the extra when `apItem == nullptr`), and guard `if (owned)` before `owned->bGeneralTopic = false` in `~ExtraInfoGeneralTopic` (`ExtraDataObjects.cpp:210`).

- **Audit Unit / Packet:** `AU-1C-1d` / `PKT-au1c1d-02` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
