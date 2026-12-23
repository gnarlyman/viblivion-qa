# G-189: `Actor::DropAddOnObjects` Null `GetTorchBone` / `GetShieldBone` Dereference on Unarmed Creature

| Field | Value |
| --- | --- |
| **ID** | `G-189` (promoted from [`S-131`](../S-131/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Null-Pointer Dereference (`PB-012`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#45`](https://github.com/gnarlyman/viblivion/pull/45)) — Runtime-confirmed `0xC0000005` on `origin/main` @ `81c0ecd` (Build `#1` on `D:\StaticAudit\vibqa`)** Captured during the [H-511](../H-511/README.md) game-data outage; this crash path does not use the missing folders. |
| **Root Cause** | `src/Oblivion/AI/Actor.cpp:9798-9830` (`Actor::DropAddOnObjects`) |

## Evidence

- **Run:** `vib_run_8` (`VIBQA_HOME=D:\StaticAudit\vibqa`, Build `#1` `static-audit-81c0ecd`, `guard_heap=0`, `frames_run=227`, `wall_seconds=23.16 s`, `clean_quit=false`; prior attempt `vib_run_5` used invalid FormID `0002370E`)
- **Exception:** `exit_code=3221225477` (**`0xC0000005`**, `params=['0x0', '0xa8']` — null read AV dereferencing `pnode->GetWorldTranslate()`)
- **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.28208.dmp` (`856.3 MB`, `MOD: D:\StaticAudit\vibqa\sandboxes\vib_run_8\Oblivion64.exe`)
- **Symbolized Fault:** `rva+0x318076 [Actor.cpp:9828]` (torch branch of `Actor::DropAddOnObjects`)
- **`Harness.log` Tail:**
  ```
  103.499 con: > setgs iDeathDropWeaponChance 100
  103.499 con: repro: $cr = FF0008FD  (player.PlaceAtMe 000C8BCF 1 0 0)
  103.799 con: > prid FF0008FD
  103.799 con: > removeallitems
  103.799 con: > additem 000352C1 1
  103.799 con: > equipitem 000352C1
  103.799 con: > additem 0002CF9F 1
  103.799 con: > equipitem 0002CF9F
  103.799 con: > kill
  ```

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe` and load any save (or start a new game).
2. Open the console (`` ` ``) and execute:
   ```
   coc TestingHall
   setgs iDeathDropWeaponChance 100
   player.PlaceAtMe 000C8BCF 1 0 0
   ```
   Click the spawned Skeleton (`SummonSkeleton1`) or select its RefID via `prid <refid>`.
3. Run:
   ```
   removeallitems
   additem 000352C1 1
   equipitem 000352C1
   additem 0002CF9F 1
   equipitem 0002CF9F
   kill
   ```
4. **Actual result:** Immediate `0xC0000005` null-pointer read access violation at `Actor.cpp:9828` (`offset 0xa8`).

## Proposed Fix

Guard both `pnode` pointers in `Actor::DropAddOnObjects` (shield branch at `Actor.cpp:9802` and torch branch at `Actor.cpp:9825`) with `if (pnode)` before calling `GetWorldTranslate()` / `GetWorldRotate()`, matching the weapon branch at `:9847`.
