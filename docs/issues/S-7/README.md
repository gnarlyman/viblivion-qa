# S-7: MagicProjectile::InitLoadGame dereferences pSpell 6 lines before if (!pCaster || !pSpell)

| Field | Value |
| --- | --- |
| **ID** | `S-7` |
| **Domain** | Game Issue (`viblivion`) / Save & Load Null-Safety (Vanilla defect) |
| **Rule / Severity** | `PB-012` / **`HIGH`** |
| **Audit Unit / Packet** | `AU-1C-1a` / `PKT-projectiles-02` (`origin/main` @ `81c0ecd`) |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 3-attempt cap reached (`vib_run_13802`/`13809` exited `0`); likely requires a slower projectile `MGEF` or confirmed active projectile in `s7_proj.ess`. |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof

- **Locations:** `src/Oblivion/Magic/MagicProjectile.cpp:205-219`
- InitLoadGame resolves pSpell via GetMagicItemByNumericID(itemID) (returns nullptr on missing .esp spell) and immediately calls pSpell->GetCostliestEffect(...) and pSpell->GetAVEffect(...) on lines 211-212 before reaching the existing `if (!pCaster || !pSpell)` deferred-deletion check on line 217. All 3 subclasses invoke MagicProjectile::InitLoadGame first.

## Chronological Witness (`T0..Tk`)

- T0: Cast a mod-added .esp projectile spell and save mid-flight.
- T1: Disable the .esp and load the save.
- T2: LoadNumericID maps missing spell to 0; GetMagicItemByNumericID(0) returns nullptr.
- T3: MagicProjectile.cpp:211 derefs nullptr->GetCostliestEffect(...) -> deterministic 0xC0000005.

## Stage-4 Runtime Proof Plan (Zero Game Code Edits)

Standard Oblivion64.exe + minimal .esp adding a projectile spell: cast, save mid-flight, disable .esp, load -> immediate 0xC0000005.

## Proposed Fix Direction & Ripple Surface

- **Fix:** Guard lines 211-213 with `if (pSpell)` while preserving deferred deletion when `!pCaster || !pSpell`.
- `HORIZONTAL_SIBLING` `src/Oblivion/Magic/MagicBallProjectile.cpp:317` — Also derefs GetAVEffect()->GetBoltSound() without null-checking GetAVEffect().
