# S-Issue: Null `NiAVObject*` Dereference in `Actor::DamageEquipment` (`Actor.cpp:4103`)

- **Classification:** Game Issue — AI/Combat/Equipment (`PB-012` `RAW_PTR_LIFETIME`)
- **Severity:** HIGH (`0xC0000005` crash)

## Root Cause
In `Actor::DamageEquipment` (`src/Oblivion/AI/Actor.cpp:4100-4103`), `node` (`GetShieldBone` / `GetWeaponBone`) is null-checked on line `:4101` (`node ? node->GetWorldTransform().m_Translate : GetLocationOnReference()`), but immediately dereferenced unconditionally on line `:4103` (`node->GetWorldTransform().m_Rotate.ToEulerAnglesZXY(...)`). `node` is `nullptr` whenever an NPC in `MiddleHighProcess` (unloaded 3D) has equipment broken by a ticking Disintegrate Armor/Weapon spell, or when a creature/skeleton lacks the bone. Line `:4092` also omits a `pCurrentProcess` null check before `pCurrentProcess->GetCurrentShield(1)`.

## Standalone Reproduction (`Oblivion64.exe`, Zero Mods)
1. Cast a multi-second Disintegrate Armor spell on a shield-bearing NPC near a cell load door so the shield breaks after several seconds.
2. Immediately exit through the load door so the NPC unloads 3D (`MiddleHighProcess`) while active magic effects continue ticking.
3. When shield health reaches `<= 0.0f`, `Oblivion64.exe` crashes with `0xC0000005` at `Actor.cpp:4103`.

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-03` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
