# G-195: OBSE `VarMap::State::Delete` Re-Poisons `VarCache` With Freed `ArrayVar*` (UAF)

| Field | Value |
| --- | --- |
| **ID** | `G-195` (promoted from [`S-211`](../S-211/README.md)) |
| **Domain** | Game Issue (`viblivion`) / Console / Script Dispatch & OBSE Runtime (`PB-002`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `FIX_PR_OPEN` — [`gnarlyman/viblivion#49`](https://github.com/gnarlyman/viblivion/pull/49) (also unaffected by closed upstream PR `#71`) |
| **Status** | **FIX PR OPEN ([`gnarlyman/viblivion#49`](https://github.com/gnarlyman/viblivion/pull/49)) — Runtime-confirmed `0xC0000005` UAF on `fork/main` @ `515fed2` (`build_id=2`), verified fixed on `4e1f0de` (`build_id=14`)** |
| **Root Cause** | `src/OBSE/VarMap.h:103-141` (`State::Insert`, `State::Delete`, `State::Reset`) |

## Evidence

- **Before (`vib_run_57`, `VIBQA_HOME=D:\StaticAudit\vibqa`, `build_id=2` `base-515fed2`, `guard_heap=1`, `clean_quit=false`):**
  - **Exception:** `0xC0000005` read AV at `0x2551458afd8`
  - **Crash Dump:** `F:\ViblivionQA\dumps\Oblivion64.exe.27276.dmp` (`5844.39 MB`, `MOD: vib_run_57`)
  - **Symbolized Fault:** `rva+0x41cae2 [ArrayVar.cpp:688]`
  - **Stack Candidates:** `rva+0x42fb66 [Commands_Array.cpp:59]` <- `rva+0x49ce5b [ExpressionEvaluator.cpp:749]` <- `rva+0x49d540 [ExpressionEvaluator.cpp:273]` <- `rva+0x4408c9 [Commands_General.cpp:38]`
- **After (`vib_run_66`, `build_id=14` `fix-s211-v2`, `4e1f0de`, `guard_heap=1`):** `exit_code=0`, `frames_run=720`, `clean_quit=true`, `Done: S-211 did not crash.`
- **Smoke (`vib_run_67`, `build_id=14`, `s_obse_core_runtime`):** `status=ok`, `exit_code=0`, `frames_run=3715`, `premise_ok=true`, `4/4` shots, `1` save, `console_errors=0`.

## How This Happens Naturally in Gameplay

Virtually every OBSE-powered mod (UI extensions, inventory/companion frameworks, quest utilities, combat overhauls) constantly creates and discards temporary arrays—including arrays containing `ar_Null`, uninitialized `array_var` slots, or references to nested child arrays (e.g., `ar_List`, `ar_Construct "array"`, or `Let a[0] := ar_Null`). When OBSE cleans up an unreferenced temporary array on the next frame, `ArrayVar::~ArrayVar()` calls `ArrayElement::Unset()` -> `GetOwningModIndex(m_owningArray)` -> `State::Get(varID)`, which finds `varID` still in `vars` and silently re-inserts the dying pointer back into `VarCache`. That ID is then recycled for the next array the mod constructs; because `State::Insert` never evicted `varID` from `VarCache`, the next lookup (e.g. `ar_Size`, element read/write) dereferences the freed `ArrayVar` memory, causing random heap corruption or an immediate CTD during normal modded play.

## Standalone Reproduction (`Oblivion64.exe` only, any save or new game)

1. Launch `Oblivion64.exe --guard-heap 1` and load any save.
2. Open the console (`` ` ``) and run:
   ```
   eval (ar_List ar_Null)
   ```
3. Wait a couple of frames, then run:
   ```
   eval ar_Size (ar_Construct "array")
   ```
4. **Actual result (before fix):** Immediate `0xC0000005` read access violation in `ArrayVar.cpp:688`.
5. **Expected result (after fix):** Evaluates cleanly with no crash.

## Fix (`gnarlyman/viblivion#49`)

- `State::Insert`: call `cache.Remove(varID);` after `vars[varID] = var;`.
- `State::Delete`: keep `delete var;` before `vars.erase(varID);` (so `~ArrayVar()` can still resolve its owning mod index) and call `cache.Remove(varID);` again immediately after `vars.erase(varID);`.
- `State::Reset`: call `cache.Reset();` inside the deletion loop immediately after each `vars.erase(toErase);` so nested arrays torn down in ascending ID order cannot dereference a freed child `ArrayVar*` re-cached during the prior iteration.
