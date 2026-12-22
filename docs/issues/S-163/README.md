# S-163: HighProcess::ProcessUseItemAt (POTYPE_AMMO) null dereference on GetCurrentWeapon(true)->pContainerObj

| Field | Value |
|---|---|
| **ID** | `S-163` |
| **Domain** | Game Issue (`viblivion`) / `AI / Ownership` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`) |
| **Severity** | `HIGH` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
In `HighProcess::ProcessUseItemAt` (`src/Oblivion/AI/HighProcess.cpp:9068-9072`), `case POTYPE_AMMO` checks whether the actor already has a bow equipped by evaluating `GetCurrentWeapon(true)->pContainerObj` without checking `GetCurrentWeapon(true) != nullptr` (unlike sibling line `8939` in the same function). Because `MiddleHighProcess::GetCurrentWeapon(true)` (`MiddleHighProcess.cpp:388-398`) returns `nullptr` whenever no weapon is currently worn, any unarmed or disarmed actor entering `POTYPE_AMMO` crashes with `0xC0000005` right before reaching the `if (!bHaveBow)` bow-equip fallback at line `9073`.

## Chronological Witness (`T0..Tk`)
- **T0 (`src/Oblivion/AI/MiddleHighProcess.cpp:388-398`):** NPC with a `UseItemAt` (`POTYPE_AMMO`) package has no worn weapon (`GetCurrentWeapon(true) == nullptr`).
- **T1 (`src/Oblivion/AI/HighProcess.cpp:8144`):** `HighProcess::Update` calls `ProcessUseItemAt(apActor)`.
- **T2 (`src/Oblivion/AI/HighProcess.cpp:9068`):** `GetCurrentWeapon(true)->pContainerObj` reads from `nullptr` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Launch `Oblivion64.exe` (`--guard-heap 1`) with a minimal `.esp` giving an unarmed NPC carrying `WeapIronBow` + `Arrow1Iron` a `UseItemAt` (`POTYPE_AMMO`) package targeting an archery target.
- **Confirming Oracle:** Immediate `0xC0000005` AV at `HighProcess.cpp:9068`.
- **Falsifying Oracle:** NPC reaches line `9075` (`GetBestWeapon(WEAPON_MARKSMAN_BOW)`) and equips the bow without faulting.

## Proposed Fix & Ripple Surface
- Cache `ItemChange* pCurWeap = GetCurrentWeapon(true);` at `HighProcess.cpp:9068` and guard `if (pCurWeap && pCurWeap->pContainerObj && ...)` matching `HighProcess.cpp:8939` and `9113-9114`.

- **Audit Unit / Packet:** `AU-1C-4-3` / `PKT-w81c4hpb-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
