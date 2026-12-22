# G-149: disabling the NPC you are talking to crashes the game

- **Classification:** Game Issue (`viblivion`) / Stability / UI / Menu: null dereference. It does not depend on the heap.
- **Status** — **Open PR** [#131](https://github.com/new-coke/viblivion/pull/131) (`0a33df8`). Disabling the speaker during dialogue still crashed on main `66e2ce4` and #115 `971ad24`. Earlier fix `231e642` passed 3/3.
- **Found:** crash hunt on upstream `main` `04cedf5` (build 164), 2026-12-16.
  - It first showed up in `s_wave2_crime_combat_havok` at 240 FPS (V#12072, dump 1340).
  - There, typed input dropped characters, so the arrest dialogue stayed open and a typed `disable` hit the speaker.
- **Fix:** branch `fix/dialog-disabled-speaker`, commit `231e642` on `gnarlyman/viblivion`, build 271.

## Symptom

When the NPC you are talking to is disabled (by the console `disable` or by a script), the game crashes on the next frame:

```
DialogMenu::DoIdle+0x1d   (null read)
InterfaceManager::Idle+0x2202
Main::OnIdle+0x88e
WinMain
```

The speaker pointer is still valid, but its AI process pointer (`pCurrentProcess`) is 0.

## Root cause

- `TESObjectREFR::Disable()` (`src/TESShared/TESObjectREFR.cpp:6031-6045`) deletes the actor's AI process and sets it to null, while the dialogue menu stays open.
- `DialogMenu::DoIdle` (`src/Oblivion/Interface/Menus/DialogMenu.cpp:211`) uses that process without a null check.
- The same unchecked use is at `:236`, which leads into `Actor.cpp:5377`, at `:281`, and in `Close()` at `:593-594` and `:604-607`.

## Fix

Under `#ifdef VIBLIVION`:
- `DoIdle` ends the conversation once when the speaker has no process, and skips the reads that need it.
- `Close()` skips the calls that need the process.

## Evidence

| Build | Runs (`s_g149_dialog_disable_speaker`, 60 FPS, normal heap) | Result |
|---|---|---|
| `main` 164 | V#12105, V#12107, V#12108 | **crash 3/3**, same stack (dump 21668) |
| fix 271 | V#12110, V#12111, V#12112 | exit 0 3/3, clean quit. Frame 2000: the dialogue is open. Frame 2300: Thoronir is gone and the dialogue is fading |

- **Regression check:** a sweep of 8 dialogue, arrest and barter scenarios on 271 (V#12113 to V#12120).
  - Every run finished with all its shots.
  - Headline scores match 164 within 0.1 pp, except `s_guard_arrest_jail` (96.29 to 98.66), which is run-to-run noise.
- **Scenario:** [`s_g149_dialog_disable_speaker`](../../../scenarios/scripts/s_g149_dialog_disable_speaker.txt).
- Raw notes are in `E:\ViblivionQA\scratch\crashhunt\` (`NOTES.md`, `sweep271_dialog.json`, `dumps\`).

## Standalone steps (`Oblivion64.exe` only)

1. Open the console and paste:
   ```
   coc ICMarketDistrictTheCopiousCoinpurse
   ```
2. After the load, open the console and paste:
   ```
   prid 0001d15d
   player.moveto 0001d15d
   activate player
   ```
   Close the console. The dialogue with Thoronir opens.
3. Open the console over the dialogue, type `disable`, press Enter and close the console. The game crashes.

## Confidence

**High** for the crash and the fix: it is deterministic 3/3 vs 0/3 with a single stack, and the cause is proven in the code. Retail was not tested. The code is ported unchanged, so Retail probably crashes too.

In the fixed runs, the console still appears open in the frame-2300 shot; the dialogue closes and the game quits cleanly.
