# G-147: a persistent object moved to another worldspace stays filed under its old cell

- **Domain:** Game Issue (`viblivion`) / Stability (teardown double free). Vanilla logic, byte-matched; the x64 build's heap catches the double free.
- **Status:** FIX ON FORK PR [#35](https://github.com/gnarlyman/viblivion/pull/35) (branch `fix/persistent-fixed-ref-key`, `8ad798b`). Found 2026-12-16 by the reference-list audit that followed [G-146](../G-146/README.md).
- **Where:** `TESWorldSpace::RemoveFromPersistentRefData` (`src/TESShared/TESWorldSpace.cpp:1813`).
  - The worldspace keeps a map of persistent fixed objects, keyed by the cell each one stands in.
  - `Script::MoveToFunctionBase` (`TESScriptFunctions.cpp:394`) sets the new position before it calls `MoveRefToNewSpace` (line 411). The removal therefore looks under the new cell, misses, and leaves the old entry behind.
  - When the old cell loads again, `AssignPersistentRefsToCell` (`TESWorldSpace.cpp:2402-2416`) makes it the object's parent. The object is now parented in one worldspace and owned by another's persistent cell.
  - A further move to a third worldspace takes the old world from that wrong parent (`TESObjectREFR.cpp:497-501, 534-538`) and adds the object to a second persistent list. At quit, both cells delete it.
- **Fix:** if the object isn't under the computed key, find its entry anywhere in the map and remove that one (`#ifdef VIBLIVION`, 23 lines).
- **Evidence** (`repro/s_C3.txt`, an `@repro` script on `s_repro_idle_long`):

  | Build | Runs | Result |
  |---|---|---|
  | 164 main `04cedf5` | V#11247, V#11251, V#11260 | 3/3 exit 0xC0000374. Stack: `ClearRefList` ← `~TESObjectCELL` ← `~TESWorldSpace` ← `TESDataHandler::ClearData` |
  | 250 fix `8ad798b` | V#11255, V#11258, V#11259 | 3/3 exit 0 |
  | 247 diag (local) | V#11246 | altar on Bruma `00003497` and Anvil `00005607` persistent lists; second delete by `00005607` |
  | 251 diag + fix (local) | V#11256, V#11257 | no list anomalies |
  | 243 G-146 fix `424f86f` | V#11248 | exit 0 (hides the crash), but the stale entry and wrong parent remain |

- **Not fixed (Retail does the same):** moves within one worldspace also leave the entry under the old cell (V#11240), and loading a save clears it. Re-filing those moves made new stale entries after a load (V#11253), so the fix leaves them alone.
- **Not tested:** Retail; PositionCell/PositionWorld on objects; fixed types other than this activator.

**Follow-up 2026-12-16: other move paths** (scripts `repro/s_P1.txt`, `s_P2.txt`, `s_P3.txt`):

| Case | 164 | Fix 250 | Diag |
|---|---|---|---|
| P1: altar moved by `PositionWorld` into AnvilWorld, old cell visited, back to Tamriel, into AnvilWorld again | 0xC0000374 (V#11274) | exit 0 (V#11269) | 247 V#11261: listed twice in Anvil's persistent cell |
| P2: persistent container `00002902` moved by `MoveTo` (the C3 sequence) | 0xC0000374 (V#11275) | exit 0 (V#11272) | 247 V#11262: on the Bruma and Anvil lists |
| P3: altar put in TestingHall with `PositionCell`, old Tamriel cell visited, back to the hall | `@expect GetInCell TestingHall` fails (V#11276): the object leaves the interior and is on no persistent list | n/a | 247 V#11263 fails; 251 (diag + fix) V#11273 passes, no anomalies |

- **Not reached:** followers and horses. Imus with `FollowPlayer` never crossed the Anvil gate door (V#11279, V#11280, V#11282, V#11284, V#11287), so that path is unverified. Door transitions go through `MoveRefToNewSpace`, which [G-146](../G-146/README.md) covers (inference).