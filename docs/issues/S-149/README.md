# S-ISSUE: Null `p1stPersonCamera` dereference in `PlayerCharacter::UpdateCamera:10883` and null `pCameraCaster` / phantom dereference in `UpdateChaseCamera:8808`

- **Classification:** Game Issue — Engine / Camera Null-Pointer Dereference (`PB-012` / `RAW_PTR_LIFETIME`)
- **Severity:** HIGH | **PR Relation:** `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT`

## Root Cause
1. `PlayerCharacter.cpp:10883,10886` calls `p1stPersonCamera->GetRotate().GetEntry(...)` when `!binDialogue`, three lines before `if (p1stPersonCamera)` (`:10889`).
2. `PlayerCharacter.cpp:8808-8809` calls `this->pCameraCaster->KeepOutOfCharacter(...)` without checking `pCameraCaster` (zeroed by `PlayerCharacter::Resurrect:1595`), and `CameraCaster.cpp:568-571` invokes `->getCollidable()` on the null branch of `(apController && apController->phkObject ? ...->getShapePhantom() : 0)`.

## Standalone Repro (`Oblivion64.exe`, zero `.esp`)
1. Launch `Oblivion64.exe` to the Main Menu.
2. Open console (`~`) and run `save mainmenu_test`.
3. `TakeSaveGameScreenShot` calls `UpdateCamera(0)` (`Main.cpp:4005`) while `p1stPersonCamera == nullptr`, crashing with `0xC0000005` at `PlayerCharacter.cpp:10883`.

- **Audit Unit / Packet:** `AU-1C-3-1` / `PKT-w71c3b-06` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **Status:** **OPEN_REPRO_DEFERRED** — 1 attempt (`vib_run_7`, `s_startup_main_menu`, `exit=0`): `save` printed `You cannot save right now` (`TESScriptFunctions.cpp:660`); `OVERLAPS_OPEN_PR(#115, gnarlyman/viblivion#16)_STILL_PRESENT`.
