# S-96: Non-`STAT` Type Confusion, Null `strncmp`, and Wrong `DetachChildAt` Receiver in `TESObjectREFR::AddFlames` / `RemoveFlames`

| Field | Value |
|---|---|
| **ID** | `S-96` |
| **Domain** | Game Issue (`viblivion`) / `Rendering / Vulkan / Shader` |
| **Rule / Axes** | `PB-012` (`RAW_PTR_LIFETIME`, `MOD_LIMITS`, `RENDER_RESOURCE`) |
| **Severity** | `MEDIUM` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN — Stage-3 static proof confirmed; queued for Stage-4 runtime verification** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Static Proof
Distinct from `S-45` (null dereference in `ModelLoader::LoadFlames` when `GetFormByNumericID` returns `nullptr`), `TESObjectREFR::AddFlames` (`src/TESShared/TESObjectREFR.cpp:6145-6190`) and `TESObjectREFR::RemoveFlames` (`4037-4073`) contain four defects:
1. **Non-`TESObjectSTAT` Type Confusion (`6156-6168`, `4049-4058`):** `FlameNode<c>` maps alphabetic `c` via `tolower(c) - 0x39`. For `'n'..'s'` (`0x35..0x3A` = built-in `TESGlobal*`), `'u'` (`0x3C` = `TESWorldSpace* Tamriel`), and `'v'..'z'` (`0x3D..0x41` = `TESSkill*`), `GetFormByNumericID` returns a **non-null** form outside the `TESObject`/`TESModel`/`TESObjectSTAT` hierarchy. C-casting it to `TESObjectSTAT*` reads `cModel` out-of-bounds past `TESGlobal` (`0xC0000005` under `--guard-heap 1`) or calls a non-existent `Clone3D`/`UnClone3D` vtable slot on `TESWorldSpace`/`TESSkill`.
2. **Unchecked `strncmp(nullptr, "BASE", 4)` (`6163`):** If any child `NiNode` of a `FlameNode*` has `GetName() == nullptr`, `strncmp` crashes immediately (`0xC0000005`).
3. **Wrong `DetachChildAt` Receiver (`6164`):** Calls `((NiNode*)pobj)->DetachChildAt(n)` instead of `apNode->DetachChildAt(n)`.
4. **Signed `char` CRT `ctype` UB (`4048-4051`, `6155-6158`):** Passes signed `char` without `(unsigned char)` cast to `isdigit`/`isalpha`/`tolower`.

## Chronological Witness (`T0..Tk`)
- **T0 (`TESDataHandler.cpp:2478,2714-2765`):** Built-in `TESGlobal` (`0x35..0x3A`) and `TESWorldSpace` (`0x3C`) forms exist in every session.
- **T1 (`TESObjectREFR.cpp:3844` / `TESScriptFunctions.cpp:1581`):** `Load3D` or console `AddFlames` runs on a NIF with `FlameNode0` + unnamed child `NiNode`, or `FlameNodeSmall` (`'S' -> 0x3A`) / `FlameNodeUpper` (`'U' -> 0x3C`).
- **T2 (`TESObjectREFR.cpp:6163, 6166-6168`):** `strncmp(nullptr, "BASE", 4)` faults immediately, or `pflameObj->cModel.Length()` / `pflameObj->Clone3D(0)` faults via OOB read / wild vtable call (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- **Flags & Fixture:** `Oblivion64.exe --guard-heap 1` + minimal `.esp`/loose `.nif` fixtures (`nif_A`: `FlameNode0` with unnamed child `NiNode`; `nif_B`: `BSXFlags=0` with `FlameNodeSmall` / `FlameNodeUpper`).
- **Steps:** `player.placeatme <FormID_A> 1` (Sub-test A); `player.placeatme <FormID_B> 1` then `<refB>.AddFlames` (Sub-test B).
- **Oracle:** Confirm `0xC0000005` in `strncmp` (Sub-test A) and in `TESObjectREFR::AddFlames` OOB/vtable dispatch (Sub-test B).

## Proposed Fix & Ripple Surface
Cast `pname[9]` to `(unsigned char)` for ctype checks, validate `pForm && pForm->GetFormType() == STAT_ID` (via `DYNAMIC_CAST` / form-type check) in `TESObjectREFR::AddFlames`, `TESObjectREFR::RemoveFlames`, **and** `ModelLoader::LoadFlames` (`S-45`), guard `pobj->GetName()` before `strncmp`, and call `apNode->DetachChildAt(n)`.

- **Audit Unit / Packet:** `AU-1B-2` / `PKT-au1b2-03` (`origin/main` @ `81c0ecd`, Wave 6 `Helium -> Neon -> Carbon`, Playbook `v1.4`)
