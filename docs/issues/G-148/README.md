# G-148: the lockpick menu reads freed sound handles while it fades out

- **Classification:** Game Issue (`viblivion`) / Stability / UI / Menu: use after free. The logic is ported unchanged from the original game.
- **Status** — **Merged** [#130](https://github.com/new-coke/viblivion/pull/130) (`ca79ad7`). Clear deleted tumbler sound handles while the lockpick menu fades. Full page heap caught 5/5 crashes before and 0/3 after.
- **Found:** crash hunt on upstream `main` `04cedf5` (build 164), 2026-12-16, with the page heap (`--guard-heap 1`).
- **Fix:** branch `fix/lockpick-close-sound-uaf`, commit `decc997` on `gnarlyman/viblivion`, build 256.

## Symptom

After a successful pick, with the page heap on, the game crashes while the lockpick menu fades out:

```
TESGameSoundHandle::IsPlaying+0xf
LockPickMenu::DoIdle+0x40
InterfaceManager::Idle+0x2202
Main::OnIdle+0x88e
WinMain
```

The faulting read is on a freed guard page. On a normal heap the read is usually silent (0 of 2 runs crashed), so players would mostly see a stale read, or rarely a crash when the memory has been reused.

## Root cause

- `LockPickMenu::Close()` (`src/Oblivion/Interface/LockPickMenu.cpp:97-104`) calls `Release()` and `delete` on the five `Lock.Tumblers[i].psoundHand`, but leaves the pointers set.
- The menu keeps receiving `DoIdle()` while it fades out.
- Because it is no longer the top menu, `DoIdle` (`:283-287`) calls `IsPlaying()` and possibly `Pause()` on each freed handle.

## Fix

Under `#ifdef VIBLIVION`, each handle is set to null after it is deleted.

## Evidence

| Build | Heap | Runs | Result |
|---|---|---|---|
| `main` 164 | page heap | `s_lockpick_sneak` V#11655, V#11674, V#11675, V#11676 (60 FPS); V#12017 (240 FPS) | **crash 5/5**, same stack (dumps 28152, 17956, 19600, 19132) |
| fix 256 | page heap | V#11677, V#11678, V#11679 | exit 0, 6/6 shots, clean quit |

Scenario: [`s_lockpick_sneak`](../../../scenarios/scripts/s_lockpick_sneak.txt). It was run with `--guard-heap 1`. Raw notes and dumps are in `E:\ViblivionQA\scratch\crashhunt\` (`NOTES.md`, `dumps\`).

## Standalone steps (`Oblivion64.exe` only)

Use a page-heap or debug-heap setup to see the crash; on a normal heap the read is silent.

1. Open the console and paste:
   ```
   tgm
   player.additem 0000000a 25
   player.setav security 100
   coc WarehouseLock
   ```
2. After the load, open the console again and paste:
   ```
   player.moveto 0002B5C7
   ```
3. Activate the gate and click **Auto Attempt**. When the lock opens, the menu fades out while it reads the freed handles.

## Confidence

**Medium-High.** The use after free is proven by the stack and by the code, and the fix stops it 3/3. The player-visible impact on a normal heap was not measured. Retail was not tested.
