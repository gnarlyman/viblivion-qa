# S-211: OBSE `VarMap::State::Delete` destroys `ArrayVar` before `vars.erase`, re-poisoning `VarCache` with freed `ArrayVar*` (UAF)

| Field | Value |
|---|---|
| **ID** | `S-211` |
| **Domain** | Game Issue (`viblivion`) / `Console / Script Dispatch` |
| **Rule / Axes** | `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `OBSE_RUNTIME`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `OVERLAPS_OPEN_PR(#71)_STILL_PRESENT` |
| **Status** | **CONFIRMED -> [`G-195`](../G-195/README.md) (PR [`gnarlyman/viblivion#49`](https://github.com/gnarlyman/viblivion/pull/49))** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
`VarMap::State::Delete(UInt32 varID)` (`src/OBSE/VarMap.h:108-120`) calls `cache.Remove(varID)` and then `delete var;` **before** `vars.erase(varID);`. During `ArrayVar::~ArrayVar()` (`src/OBSE/ArrayVar.h:158-167`), `ArrayElement::Unset()` (`src/OBSE/ArrayVar.cpp:213-220`) calls `g_ArrayMap.GetOwningModIndex(m_owningArray)` -> `State::Get(varID)`, which finds `varID` still in `vars` and re-inserts `{varID, dying_var}` into `VarCache` (`VarMap.h:92`). When the element holds `ArrayID == 0` (`ar_Null` or uninitialized `array_var`) or an unloaded/missing child `ArrayID`, `RemoveReference` calls `Get(*ref)` -> `NULL` without overwriting `VarCache`. `State::Delete` then frees `var`, erases `varID` from `vars`, and recycles `varID`, while `State::Insert` (`VarMap.h:103-106`) never invalidates `VarCache`, causing the next `Get(varID)` to return the freed `ArrayVar*`. Open PR `#71` leaves `VarMap.h` untouched.

## Chronological Witness (`T0..T4`)
- **T0 (`src/OBSE/ArrayVar.cpp:124-138`):** Script creates array `a` (`ID = 1`), stores `ar_Null`/empty `array_var` in `a[0]` (`m_dataType = kDataType_Array`, `Data.num = 0`), and drops `a`.
- **T1 (`src/OBSE/VarMap.h:113-115`):** `g_ArrayMap.Clean()` -> `State::Delete(1)` clears `cache`, then executes `delete var` before `vars.erase(1)`.
- **T2 (`src/OBSE/ArrayVar.cpp:216`, `src/OBSE/VarMap.h:92`):** `~ArrayVar()` -> `Unset()` -> `GetOwningModIndex(1)` -> `State::Get(1)` re-populates `cache` with `{1, dying_var}`.
- **T3 (`src/OBSE/ArrayVar.cpp:584`, `src/OBSE/VarMap.h:116-119`):** `RemoveReference` calls `Get(0)` (no cache overwrite), `var` is freed, `vars.erase(1)` runs, and ID `1` is marked available with `cache` still holding `{1, freed_var}`.
- **T4 (`src/OBSE/VarMap.h:86-89,103-106`):** Next `ar_Construct` reuses ID `1` (`State::Insert` leaves `cache` stale) and `ar_Size` / `Get(1)` dereferences freed `ArrayVar*`.

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
1. Run `Oblivion64.exe --guard-heap 1` with a minimal OBSE `.esp` script.
2. Frame 1: construct array `a`, assign `let a[0] := ar_Null`, clear `let a := ar_Null`.
3. Frame 2 (after `OnFrame` `Clean()`): construct array `b` and evaluate `ar_Size b`.
4. **Confirming Oracle:** Immediate `0xC0000005` UAF crash reading freed `ArrayVar` page.
5. **Falsifying Oracle:** `ar_Size b` returns `0` cleanly with no freed-page access.

## Proposed Fix & Ripple Surface
- In `VarMap::State::Delete` (`src/OBSE/VarMap.h:110-117`), extract theowning mod index or erase/remove `varID` after `delete var` **and** call `cache.Remove(varID)` again after `vars.erase(varID)` (or pass `m_owningModIndex` directly to `ArrayElement::Unset` so `~ArrayVar` never re-queries `g_ArrayMap`).
- Also call `cache.Remove(varID)` (or `cache.Insert(varID, var)`) inside `VarMap::State::Insert` (`VarMap.h:103-106`) and `cache.Reset()` at the end of `VarMap::State::Reset` (`VarMap.h:136`).

- **Audit Unit / Packet:** `AU-1D-2-2` / `PKT-w81d22-06` (`origin/main` @ `81c0ecd`, Wave 8 `Helium -> Neon -> Carbon`, Playbook `v1.5`)
