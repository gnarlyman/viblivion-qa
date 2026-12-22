# S-99: `GetControllerManagerSaveSize` vs `SaveControllerManager` `UInt8` Sequence-Name Truncation Corrupts `.ess` Records

| Field | Value |
|---|---|
| **ID** | `S-99` |
| **Domain** | Game Issue (`viblivion`) / `Save / Serialization` |
| **Rule / Axes** | `PB-003` (`SAVELOAD_SYMMETRY`, `BUFFER_ARITHMETIC`, `MOD_LIMITS`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`TESObjectREFR::GetControllerManagerSaveSize` (`src/TESShared/TESObjectREFR.cpp:3758-3759`) computes active animation sequence name length as `UInt32 n = strlen(pseq->GetName())` and adds `n + 1` to `isize`, whereas `TESObjectREFR::SaveControllerManager` (`src/TESShared/TESObjectREFR.cpp:5728-5730`) truncates the length to `UInt8 clength = (UInt8)strlen(pseq->GetName())` (`n % 256`) and writes only `clength` name bytes. Because Gamebryo `.nif`/`.kf` string tables use 32-bit length prefixes, any active `NiControllerSequence` with a name `>= 256` bytes causes `SaveControllerManager` to write `256 * (n / 256)` fewer bytes than `GetSaveSize` / `GetAttachedAnimationSaveSize` promised:
- Subsequent `TESObjectREFR::SaveGame` fields (`CHANGE_REFR_HAVOK_MOVE`, `CHANGE_REFR_SCALE`) shift `256 * k` bytes earlier, while `256 * k` bytes of uninitialized `FormHeap` memory leak into the tail of the `.ess` `ChangeObject` record.
- On reload, `TESObjectREFR::LoadGame` (`5363-5365`) passes the oversized `isize` to `QueueAttachedAnimationLoad`, swallowing the adjacent Havok/Scale fields, reading garbage heap bytes for Havok/Scale, failing sequence lookup in `LoadControllerManager` (`7320`), and failing the exact-consumption check in `TESSaveLoadGame::LoadHavokDataForReference` (`TESSaveLoadGame.cpp:4275-4276`).
- The same `GetControllerManagerSaveSize` / `SaveControllerManager` pair corrupts `MagicModelHitEffect` and `BSTempEffectParticle` `.ess` serialization.

## Chronological Witness (`T0..Tk`)
- **T0:** Non-actor animated ref with a 260-byte `NiControllerSequence` name is activated (`CHANGE_REFR_ANIMATION`) and scaled (`CHANGE_REFR_SCALE`).
- **T1 (`TESObjectREFR.cpp:3758-3759, 4616-4617`):** `SaveGame` writes `isize` incorporating `n = 260`.
- **T2 (`TESObjectREFR.cpp:5728-5730`):** `SaveControllerManager` writes `clength = (UInt8)260 = 4` and 4 name bytes (256 bytes short), shifting `fRefScale` inside `isize` and emitting 256 uninitialized heap bytes at record end.
- **T3 (`TESSaveLoadGame.cpp:4272-4276`, `TESObjectREFR.cpp:7309-7325`):** Reload swallows `fRefScale` into `QueueAttachedAnimationLoad`, reads uninitialized tail bytes as `fRefScale`, drops the active sequence, and fails the `LoadAttachedAnimations` buffer-empty check.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags / Fixture:** `--guard-heap 1` + minimal `s_ctrl_seq_260.esp` + `.nif` (`ACTI`/`DOOR` ref `<AnimRefID>` with 260-char `NiControllerSequence` name).
- **Steps:**
  1. Launch `Oblivion64.exe`, activate `<AnimRefID>`, run `<AnimRefID>.setscale 1.25`, and run `save s_ctrl_seq_260`.
  2. Verify `usSize - actualAnimBytes == 256` and 256 trailing heap bytes in `s_ctrl_seq_260.ess` via `savescan`, then run `load s_ctrl_seq_260` and confirm `<AnimRefID>.getscale` is corrupted and animation state is lost.

## Proposed Fix & Ripple Surface
- Clamp serialized `NiControllerSequence` name length identically to `std::min<size_t>(strlen(pseq->GetName()), 255)` in **both** `TESObjectREFR::GetControllerManagerSaveSize` and `TESObjectREFR::SaveControllerManager` (preserving Retail `.ess` `UInt8` wire format without sizer/writer drift), and update `TESObjectREFR::LoadControllerManager` (`7320`) to match `strncmp(pCandidate->GetName(), pname, 255)` when `clength == 255`.
- Verify all three callers (`TESObjectREFR`, `MagicModelHitEffect`, `BSTempEffectParticle`) round-trip cleanly.

- **Audit Unit / Packet:** `AU-1B-2` / `PKT-au1b2-07` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
