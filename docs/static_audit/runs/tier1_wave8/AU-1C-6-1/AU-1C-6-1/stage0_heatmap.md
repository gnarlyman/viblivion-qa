# Stage-0 Heatmap: `AU-1C-6-1`

- **Title:** Remaining Oblivion/AI units (part 1/2)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (25):** `src/Oblivion/AI/Actor_Magic.cpp`, `src/Oblivion/AI/AlarmPackage.cpp`, `src/Oblivion/AI/AlarmPackage.h`, `src/Oblivion/AI/BSDoorHavokController.cpp`, `src/Oblivion/AI/BSDoorHavokController.h`, `src/Oblivion/AI/BSPlayerDistanceCheckController.cpp`, `src/Oblivion/AI/BSPlayerDistanceCheckController.h`, `src/Oblivion/AI/Character.cpp`, `src/Oblivion/AI/Character.h`, `src/Oblivion/AI/Creature.cpp`, `src/Oblivion/AI/Creature.h`, `src/Oblivion/AI/DefaultCombatStyle.cpp`, `src/Oblivion/AI/DefaultCombatStyle.h`, `src/Oblivion/AI/DialoguePackage.cpp`, `src/Oblivion/AI/DialoguePackage.h`, `src/Oblivion/AI/FleePackage.cpp`, `src/Oblivion/AI/FleePackage.h`, `src/Oblivion/AI/MobileObject.cpp`, `src/Oblivion/AI/MobileObject.h`, `src/Oblivion/AI/ModifierList.cpp`, `src/Oblivion/AI/ModifierList.h`, `src/Oblivion/AI/Procedure.cpp`, `src/Oblivion/AI/Procedure.h`, `src/Oblivion/AI/ReferenceProcessList.cpp`, `src/Oblivion/AI/ReferenceProcessList.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 7 of 11 raw fields
- **Heuristic Findings:** 20

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## `[P0-RAW-PTR-ANCHOR]` Raw Pointer Fields Without Cross-Sink Clears
- **`RAW_FORM_PTR_FIELD`** `Crime::pcrimetarget` (`src/Oblivion/AI/AlarmPackage.h:94`) — `save_reads`: src/Oblivion/AI/AlarmPackage.cpp:344 (Crime::SaveGame), src/Oblivion/AI/AlarmPackage.cpp:345 (Crime::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `Crime::pcriminal` (`src/Oblivion/AI/AlarmPackage.h:95`) — `save_reads`: src/Oblivion/AI/AlarmPackage.cpp:348 (Crime::SaveGame), src/Oblivion/AI/AlarmPackage.cpp:349 (Crime::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `Crime::pOwnership` (`src/Oblivion/AI/AlarmPackage.h:104`) — `save_reads`: src/Oblivion/AI/AlarmPackage.cpp:356 (Crime::SaveGame), src/Oblivion/AI/AlarmPackage.cpp:357 (Crime::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `DialoguePackage::pTalkingActor` (`src/Oblivion/AI/DialoguePackage.h:73`) — `save_reads`: src/Oblivion/AI/DialoguePackage.cpp:136 (DialoguePackage::SaveGame), src/Oblivion/AI/DialoguePackage.cpp:137 (DialoguePackage::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `DialoguePackage::pActor` (`src/Oblivion/AI/DialoguePackage.h:81`) — `save_reads`: src/Oblivion/AI/DialoguePackage.cpp:140 (DialoguePackage::SaveGame), src/Oblivion/AI/DialoguePackage.cpp:141 (DialoguePackage::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `DialoguePackage::pTargetActor` (`src/Oblivion/AI/DialoguePackage.h:82`) — `save_reads`: src/Oblivion/AI/DialoguePackage.cpp:144 (DialoguePackage::SaveGame), src/Oblivion/AI/DialoguePackage.cpp:145 (DialoguePackage::SaveGame); `tick_reads`: none; `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `FleePackage::pTeleportDoor` (`src/Oblivion/AI/FleePackage.h:101`) — `save_reads`: src/Oblivion/AI/FleePackage.cpp:257 (FleePackage::SaveGame), src/Oblivion/AI/FleePackage.cpp:258 (FleePackage::SaveGame); `tick_reads`: none; `sink_clears`: 0

## Active-Line Heuristic Hits
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/AlarmPackage.cpp:527` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `LOG_SAVE_SIZE((UInt16)isize - base, OBLIVION_SRC_LINE(0x1F3, 0x1EE, 0x1EE), ".\\AI\\AlarmPackage.cpp");`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/AlarmPackage.cpp:1` — Check Save/Load quartet symmetry for AlarmPackage. | `AlarmPackage: found=['GetSaveSize', 'LoadGame', 'SaveGame'], missing=['InitLoadGame']`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1080` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s attacking %s no one cared", GetFullName(), apRef->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1090` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s got away with attacking %s", GetFullName(), apRef->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1183` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s been Murdered by %s and sent to  %s ", ptargactor->GetFullName(), GetFullName(), pactor->GetFullName`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1191` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s  murdering %s no one cared", GetFullName(), apRef->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1200` — Stream/string write into buffer (buffer2); verify length clamp. | `sprintf(buffer2, "%s got away with murdering %s", GetFullName(), apRef->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1276` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "alarm Trespass sent to  %s ", pactor->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1388` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s got away with stealing horse", GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1501` — Stream/string write into buffer (string); verify length clamp. | `sprintf(string, "%s %s %s", GetFullName(), sGotAwayWithStealing.String(), apObj->GetObjectTypeName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Character.cpp:1553` — Stream/string write into buffer (buffer); verify length clamp. | `sprintf(buffer, "%s  tried to pickpocket %s and %s did not care", pPlayer->GetFullName(), (pcrime->GetCrimeTarget())->Ge`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/DialoguePackage.cpp:155` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `if ((UInt16)isize)`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/FleePackage.cpp:227` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `LOG_SAVE_SIZE((UInt16)isize - base, 0x1D6, ".\\AI\\FleePackage.cpp");`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/MobileObject.cpp:135` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, (PROCESS_TYPE)this->pCurrentProcess->GetProcessLevel());`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/MobileObject.cpp:252` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, aeCurrentList);`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/MobileObject.cpp:275` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, (PROCESS_TYPE)this->pCurrentProcess->GetProcessLevel());`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/MobileObject.cpp:397` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, (PROCESS_TYPE)pCurrentProcess->GetProcessLevel());`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/MobileObject.cpp:789` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, (PROCESS_TYPE)this->pCurrentProcess->GetProcessLevel());`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/AI/ModifierList.cpp:744` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `*pcount = (UInt16)icount;`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/ModifierList.cpp:1` — Check Save/Load quartet symmetry for ModifierList. | `ModifierList: found=['GetSaveSize', 'LoadGame', 'Revert', 'SaveGame'], missing=['InitLoadGame']`

