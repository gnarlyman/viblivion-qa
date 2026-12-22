# S-Issue: Dropped Float Vararg in `Actor::AttackHandling` `Interface::PrintLine` (`Actor.cpp:7027`) & Unbounded `sprintf` (`Actor.cpp:6949`)

- **Classification:** Game Issue — Vanilla byte-matching decompilation discrepancy (dropped x87 float vararg) & x64 varargs UB / Stack buffer hardening (`PB-004`)
- **Severity:** HIGH (`0xC0000005` crash in zero-mod game)

## Root Cause
1. `Actor::AttackHandling` (`src/Oblivion/AI/Actor.cpp:7027-7028`) calls `Interface::PrintLine("%.20s reflected %.1f points of %s damage to %.20s!", GetFullName(), ActorValue::GetActorValueName(ActorValue::HEALTH), target->GetFullName())`, passing **3** varargs for **4** format specifiers (`reflected` omitted). On Windows x64 `va_list`, `%.1f` consumes `R8` (`GetActorValueName`), `%s` consumes `R9` (`target->GetFullName()`), and the trailing `%.20s` dereferences unpassed stack slot `[RSP+0x28]` as `const char*` (`0xC0000005`).
2. `Actor.cpp:6948-6951` formats GMST strings `sSuccessfulSneakAttackMain` and `sSuccessfulSneakAttackEnd` into `char buffer[300]` via unbounded `sprintf`.

## Standalone Reproduction (`Oblivion64.exe`, Any Save / New Game, Zero Mods)
1. Open console, run `ToggleVerbose`, click any NPC, and run `setav ReflectDamage 50` (or fight a vanilla Clannfear).
2. Hit the target with a melee attack (optionally after a sneak attack so `[RSP+0x28]` holds non-zero stack data).
3. `Oblivion64.exe` crashes with `0xC0000005` inside `Interface::PrintLine` (or emits corrupted `0.0 points of <TargetName> damage` output).

- **Audit Unit / Packet:** `AU-1C-2-1` / `PKT-w71c2a-02` (`origin/main` @ `81c0ecd`, Wave 7 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
- **PR Relation:** `NONE`
