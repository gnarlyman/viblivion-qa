# Stage-0 Heatmap: `AU-1C-2-1`

- **Title:** Actor core lifecycle & AI hooks (part 1/2)
- **Invariant Axes:** RAW_PTR_LIFETIME, TEARDOWN_ORDER, SAVELOAD_SYMMETRY, ITERATOR_INVALIDATION
- **Source Files (1):** `src/Oblivion/AI/Actor.cpp`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 0 of 0 raw fields
- **Heuristic Findings:** 21

## Overlapping Open PRs
- `gnarlyman/viblivion#16`: Test: combine PR #113 (threaded rendering & bFSR), PR #115 (fixed-60Hz physics), and PR #139 (clock precision)
- `gnarlyman/viblivion#41`: Resurrect: drop the ExtraPackage that shares a deleted created package (G-156)
- `gnarlyman/viblivion#43`: Clear an arrow's shooter when the shooter is destroyed (G-162)
- `new-coke/viblivion#115`: Physics: decouple fixed-60Hz simulation, sub-tick look, and render interpolation

## Active-Line Heuristic Hits
- **`PTR_TRUNC_CAST`** `src/Oblivion/AI/Actor.cpp:11197` — PTR_TRUNC_CAST | `fakeCollisionData.iID = (UInt32)(uintptr_t)apBody + (UInt32)(uintptr_t)this;`
- **`RAW_WIN32_OR_POINTER_HASH_TRUNC`** `src/Oblivion/AI/Actor.cpp:11408` — RAW_WIN32_OR_POINTER_HASH_TRUNC | `collisionData.iID = (SInt32)(intptr_t)this + (SInt32)(intptr_t)body;`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/Actor.cpp:4572` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, (PROCESS_TYPE)aeCurrentList);`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/Actor.cpp:6270` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, aeCurrentList);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:6949` — Stream/string write into buffer (buffer); verify length clamp. | `sprintf(buffer, "%s%d%s", sSuccessfulSneakAttackMain.uValue.str, (SInt32)sneakMult,`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/Actor.cpp:10559` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, pCurrentProcess->GetProcessLevel());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14180` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, "ACTOR INFO: %s", apActor->GetFullName());`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14183` — Stream/string write into buffer (acFormat); verify length clamp. | `strcpy(acFormat, "%s: %.1f/%d");`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14191` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, ActorValue::GetActorValueName((ActorValue::Index)i), (double)apActor->GetActorFloatValue((Ac`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14194` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, ActorValue::GetActorValueName((ActorValue::Index)i), (double)apActor->GetActorFloatValue((Ac`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14201` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, ActorValue::GetActorValueName((ActorValue::Index)i), (double)apActor->GetActorFloatValue((Ac`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14210` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, "COMBAT", (double)apActor->GetActorFloatValue(ActorValue::ARMORER),`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14214` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, "MAGIC", (double)apActor->GetActorFloatValue(ActorValue::ALCHEMY),`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14218` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, "STEALTH", (double)apActor->GetActorFloatValue(ActorValue::ACROBATICS),`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14227` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, ActorValue::GetActorValueName((ActorValue::Index)i), (double)apActor->GetActorFloatValue((Ac`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14249` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, acFormat, ActorValue::GetActorValueName((ActorValue::Index)i), (double)apActor->GetActorFloatValue((Ac`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14271` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, "%.20s: %.1f%%", pText, (double)pItem->GetItemHealth(true));`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14279` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, "%.20s: %ddmg %.1f%%", pText, usDamage, (double)pItem->GetItemHealth(true));`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14338` — Stream/string write into buffer (acBuffer); verify length clamp. | `sprintf(acBuffer, "%s %s", GetFullName(), sEssentialCharacterDown.uValue.str);`
- **`UNCHECKED_READBUF_SIZE`** `src/Oblivion/AI/Actor.cpp:14692` — Stream/string write into buffer (wavFileName); verify length clamp. | `strcpy(wavFileName, apSoundFile);`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/Actor.cpp:1` — Check Save/Load quartet symmetry for MobileObject. | `MobileObject: found=['InitLoadGame', 'LoadGame', 'Revert'], missing=['GetSaveSize', 'SaveGame']`

