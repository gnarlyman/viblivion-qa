# S-11: TelekinesisEffect::Update dereferences grabSpring before null check (+ unchecked line 216)

| Field | Value |
| --- | --- |
| **ID** | `S-11` |
| **Domain** | Game Issue (`viblivion`) / Magic Null-Safety (Vanilla defect) |
| **Rule / Severity** | `PB-012` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1c` / `PKT-effects-03` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **REFUTED_AT_RUNTIME (Windows x64)** — `vib_run_13796` lifted cuirass `1027.17 -> 1142.44` and Jump dropped it cleanly; `bhkUnaryAction.h:40` `operator*()` checks `this ? (hkUnaryAction*)phkObject : 0`, retained by MSVC (latent C++ null-`this` UB under Clang/GCC). |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/TelekinesisEffect.cpp:205-227; src/BSHavok/bhkUnaryAction.h:85-89`
- TelekinesisEffect::Update calls grabSpring->GethkRigidBody() (reads **this) at line 209 — 15 lines before its own `if (!grabSpring || ...)` check at line 224. PlayerCharacter::UpdateMouseSpring / DestroyMouseSpring clear spGrabSpring without dispelling TelekinesisEffect. Line 216 also derefs GetGrabObject()/GetCasterStatsObject() unchecked.

## Chronological Witness (`T0..Tk`)

- T0: Cast Telekinesis (`player.addspell 00027F7F`) on loose clutter.
- T1: Strafe behind a pillar/wall (or open inventory/drop item) while spell duration is active.
- T2: DestroyMouseSpring sets spGrabSpring = nullptr without dispelling TelekinesisEffect.
- T3: Next Update calls grabSpring->GethkRigidBody() on nullptr -> immediate 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe (no --guard-heap needed): `player.addspell 00027F7F; player.setav magicka 500`, cast on cup/book, strafe behind pillar or open inventory -> 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Guard `if (!grabSpring) { Dispel(false); return; }` before line 209 and null-check `pCaster->GetCasterStatsObject()` + its `GetParentCell()` at line 216.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/TelekinesisEffect.cpp:107` — RemoveSpring:107 also calls `prb->activate()` right after ternary that can yield 0.
