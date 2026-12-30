# G-208 · Autosave crashes after hours of play: one person's save record grows past 64 KB

| Field | Value |
| --- | --- |
| **Domain** | Game Issue (`viblivion`) / Saves, inventory (also in Retail) |
| **Status** | **OPEN.** Cause proven from the full memory dump and the saves. Core reproduced in build 385 and in Retail. |
| **Crash** | `0xC0000374` (heap corruption), `ntdll.dll+0x117eb5`, build 385, 2026-12-27 06:05, AI session `batch1_knight_030` |
| **Dump** | `F:\ViblivionQA\dumps\kept\batch1_knight_030\Oblivion64.exe.18796.dmp` (full memory) |
| **Runs** | `V#15115` / `R#15114` (20 daggers), `V#15112` / `R#15113` (one fight) |

## What happens

- The game crashes during an autosave (door) after a long session without loading a save.
- Stack: `_free_base` ← `TESSaveLoadGame::SaveGame+0x5f4` (TESSaveLoadGame.cpp:1237, `DestroyBuffer`) ← `Autosave+0x77` (:627) ← `InterfaceManager::PostIdleStuff+0x548` ← `Main::OnIdle+0xa1c`.

## Cause

1. **The record size has 16 bits.** `SaveGame` (TESSaveLoadGame.cpp:1222-1237) keeps the size of a changed form in a `UInt16`, allocates that many bytes and lets the form write itself with an unchecked `memcpy`.
   - In the dump: form `00017826`, type `0x32` (ACHR), flags `0x2C000004`.
   - Written: `0x15199` = 86,425 bytes. Allocated: `0x5199` = 20,889 bytes. So 64 KB went past the end of the buffer.
2. **The record is full of "worn" marks.** `00017826` is Caldana Monrius of New Sheoth. The Iron Shortsword (`00000C0D`) in the inventory has 28,717 extra lists, each with only `ExtraWorn`.
3. **Each `AddItem` of a weapon adds one mark.**
   - `Actor::AddBoundObjectItem` (Actor.cpp:2521-2526) calls `EquipObject(best weapon)` without asking whether it is worn already. The same step in `RemoveItem` (Actor.cpp:3950-3951) does ask: `!pchange->GetWorn(false)`.
   - For people far away (`LowProcess`) `GetCurrentWeapon` is always 0 (BaseProcess.h:390), so nothing is taken off first.
   - `InventoryChanges::AddWorn` then counts the item as "one unworn left": `GetExtraTotalCount` skips worn lists, and `GetExtraTotalDefaultCount` skips them too, because `IsExtraDefaultforContainer(false)` is false for `ExtraWorn`. So it adds a new worn list each time.
4. **Two duelists do it on every frame.** The fight scripts of Caldana and Muurine (`OnPackageStart`: `AddItem` a weapon, then `AddScriptPackage` on the partner; `OnPackageChange`: `RemoveItem`) can keep restarting each other after 22:00.
   - In the saves that grow, Muurine still holds the Tuesday fight package `00080D0E` at 08:20 the next morning. In calm saves not.
   - Growth: about 60 marks per second of play (17 → 9,791 in 274 s), with the player in Bravil and Tamriel dungeons the whole time.
   - It began after two fast travels: one that ended at 20:51 (inside the fight hours), one from 21:16 to 01:50.
   - Seen in two of three characters (`batch1_neutral_022` reached 3,243).

Loading a save cleans the marks down to one, in both games. So it only hits long sessions, and the last good save is fine.

## Checked in both games

Scenario [`s_g208_worn_marks`](s_g208_worn_marks.txt) (copy here, also in `scenarios/scripts/`), started from the save `batch1_knight_030_t09499`:

| Step | Build 385 | Retail |
| --- | --- | --- |
| Before | 1 mark | 1 mark |
| 20 × `additem 19171 1` on `00017826` | 21 marks, record 277 → 349 bytes | 21 marks, 282 → 354 bytes |
| Instead: wait into the fight hours and out again | 2 marks | 2 marks |

- **So the bug is in the original game too.** The original has the same 16-bit size.
- **Not reproduced:** the endless restart itself (item 4). One fight with two waits, a clock jump over the fight and one over midnight each gave no runaway growth. It is proven by the saves of the session only.

## Standalone steps (`Oblivion64.exe` only)

From any save outside New Sheoth, in the console:

```
save g208_before
prid 00017826
additem 19171 1
additem 19171 1
additem 19171 1
additem 19171 1
additem 19171 1
save g208_after
```

- The record of `00017826` in `g208_after.ess` holds five more extra lists `01 00 1B` than in `g208_before.ess`.
- About 21,800 repeats bring the record past 64 KB; the next save then overruns its buffer. Not run to the end by hand.

## Fix proposal

- **Stop the growth:** in `Actor::AddBoundObjectItem`, equip only when `!pitem->GetWorn(false)`, as the `RemoveItem` path does.
- **Make the save safe:** in `TESSaveLoadGame::SaveGame`, compute the size in 32 bits. When it does not fit in 16 bits, leave out that record (and log the form ID) instead of writing past the buffer. The file format has only 16 bits for it.
- **Both are needed:** other lists can grow as well, and a save must never damage memory.
- **Check:** `s_g208_worn_marks` must end with 1 mark.

## Fix & Verification (Build 394, [gnarlyman/viblivion#92](https://github.com/gnarlyman/viblivion/pull/92))

- **PR:** [`gnarlyman/viblivion#92`](https://github.com/gnarlyman/viblivion/pull/92) (`f74dcb54` onto `stack/1-save-extradata`).
- **`Actor::AddObjecttoContainer` (`Actor.cpp:2524`):** Under `#ifdef VIBLIVION`, guard auto-equip of `GetBestWeapon(WEAPON_NONE)` with `!pitem->GetWorn(false)` (matching `Actor.cpp:3951`).
  - Verified on `s_g208_worn_marks` (`V#15239`, Build `#394`, `TES4_GUARD_HEAP=1`): `00000C0D` Iron Shortsword on `00017826` stays at `1` `ExtraWorn` list (`282 -> 294` bytes, `+12` bytes solely for `00019171` Iron Dagger; previously `1 -> 21` lists and `277 -> 349` bytes in `V#15115`).
- **`TESSaveLoadGame::SaveGame` & `UnloadForm` + `InventoryChanges::GetSaveSize32`:** Compute 32-bit record size and serialize inside a bounded `ScopedBoundedSaveBuffer` before writing `SaveFormHeader`. Records exceeding `65,535` bytes are omitted and logged to `SaveErrors.log`.
  - Verified under `TES4_GUARD_HEAP=1` with a `67,854`-byte container record (`g208_over64k.txt`): Build `#393` (`V#15369`) crashes immediately on `save` with `0xC0000005` (`3221225477`) at frame `331`, while Build `#394` (`V#15379`) skips `FF0008FD`, logs `SaveGame: skipped oversized form FF0008FD (type 31, flags 08000002, 67854 bytes > 65535)` to `SaveErrors.log`, and finishes cleanly (`exit_code=0`, `Repro.log: DONE`).

### 2026-12-28, three guard-heap crashes of 27 December belong here

- `V#15255` (build 393), `V#15264` (394) and `V#15369` (393) ran with `--guard-heap 1` and ended in `memcpy`, called from `TESSaveLoadGame::LoadGameData` or `SaveGameData` under `InventoryChanges` and `ExtraDataList`: past the end of the save buffer.
- Repeated with the same settings on build 399, which has `fix/g208-save-buffer-worn-marks`: `V#15446` and `V#15450` (`s_g208_worn_marks`) and `V#15447` (`s_look_around`) end clean.

## Unofficial Shivering Isles Patch (USIP v1.6.2) Binary `.esp` Audit (2026-12-30)

- **Classification:** **Hybrid — Original Oblivion Engine C++ Bug (fixed by fork PR `#92`) + Vanilla Data Trigger (fixed by USIP v1.3.0 / v1.5.0, assumed solved on modded runs).**
- **Binary `.esp` confirmation (`Unofficial Shivering Isles Patch.esp`):** All 5 Crucible Fight Club scripts add `RemoveItem WeapClub 32767` in `OnPackageStart` / `OnPackageChange` (`0x00019EC9 SEMuurineScript`, `0x0005090E SECutterSCRIPT`, `0x00050912 SEMazaddhaSCRIPT`, `0x0005092E SEUshnarGraShadborgobSCRIPT`, `0x00080D0F SECaldanaMonriusScript`), preventing the sparring-weapon accumulation loop behind `00017826`. Engine PR `#92` remains necessary against the `UInt16` save overflow and duplicate `ExtraWorn` stacking.
