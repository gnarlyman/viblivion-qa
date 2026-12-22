# Stage-0 Heatmap: `AU-1C-1a`

- **Title:** Pilot A1: Arrow & Magic projectiles + teardown pack
- **Invariant Axes:** RAW_PTR_LIFETIME, SAVELOAD_SYMMETRY, X64_PORT_ABI
- **Source Files (13):** `src/Oblivion/AI/ArrowProjectile.cpp`, `src/Oblivion/AI/ArrowProjectile.h`, `src/Oblivion/Magic/MagicBallProjectile.cpp`, `src/Oblivion/Magic/MagicBallProjectile.h`, `src/Oblivion/Magic/MagicBoltProjectile.cpp`, `src/Oblivion/Magic/MagicBoltProjectile.h`, `src/Oblivion/Magic/MagicFogProjectile.cpp`, `src/Oblivion/Magic/MagicFogProjectile.h`, `src/Oblivion/Magic/MagicProjectile.cpp`, `src/Oblivion/Magic/MagicProjectile.h`, `src/Oblivion/Magic/MagicProjectile.inl`, `src/Oblivion/Magic/MagicSprayProjectile.cpp`, `src/Oblivion/Magic/MagicSprayProjectile.h`
- **Raw-Pointer Anchors (`[P0-RAW-PTR-ANCHOR]`):** 4 of 6 raw fields
- **Heuristic Findings:** 7

## `[P0-RAW-PTR-ANCHOR]` Raw Pointer Fields Without Cross-Sink Clears
- **`RAW_FORM_PTR_FIELD`** `CollisionInfo::pCollidee` (`src/Oblivion/AI/ArrowProjectile.h:44`) — `save_reads`: src/Oblivion/AI/ArrowProjectile.cpp:868 (ArrowProjectile::SaveGame), src/Oblivion/AI/ArrowProjectile.cpp:869 (ArrowProjectile::SaveGame); `tick_reads`: src/Oblivion/AI/ArrowProjectile.cpp:618 (ArrowProjectile::ChangeProcessLevel), src/Oblivion/AI/ArrowProjectile.cpp:620 (ArrowProjectile::ChangeProcessLevel); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `CollisionInfo::pClosestObject` (`src/Oblivion/AI/ArrowProjectile.h:47`) — `save_reads`: src/Oblivion/AI/ArrowProjectile.cpp:873 (ArrowProjectile::SaveGame), src/Oblivion/AI/ArrowProjectile.cpp:879 (ArrowProjectile::SaveGame); `tick_reads`: src/Oblivion/AI/ArrowProjectile.cpp:1061 (ArrowProjectile::FinishInitLoadGame), src/Oblivion/AI/ArrowProjectile.cpp:1789 (ArrowProjectile::ProcessCollisionReference); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `CollisionInfo::pShooter` (`src/Oblivion/AI/ArrowProjectile.h:205`) — `save_reads`: src/Oblivion/AI/ArrowProjectile.cpp:838 (ArrowProjectile::SaveGame), src/Oblivion/AI/ArrowProjectile.cpp:839 (ArrowProjectile::SaveGame); `tick_reads`: src/Oblivion/AI/ArrowProjectile.cpp:1025 (ArrowProjectile::FinishInitLoadGame); `sink_clears`: 0
- **`RAW_FORM_PTR_FIELD`** `MagicProjectile::pCaster` (`src/Oblivion/Magic/MagicProjectile.h:154`) — `save_reads`: src/Oblivion/Magic/MagicProjectile.cpp:142 (MagicProjectile::SaveGame); `tick_reads`: none; `sink_clears`: 0

## Active-Line Heuristic Hits
- **`PTR_TRUNC_CAST`** `src/Oblivion/AI/ArrowProjectile.cpp:884` — PTR_TRUNC_CAST | `UInt32 iblockHeader = (UInt32)(uintptr_t)psCollisionData->pClosestObject;`
- **`PTR_TRUNC_CAST`** `src/Oblivion/AI/ArrowProjectile.cpp:2115` — PTR_TRUNC_CAST | `fakeCollisionData.iID = (UInt32)(uintptr_t)pTargetBody + (UInt32)(uintptr_t)this;`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ArrowProjectile.cpp:707` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, GetCurrentProccesType());`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ArrowProjectile.cpp:718` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, aeCurrentList);`
- **`UNLINK_BEFORE_CHILD_DTOR`** `src/Oblivion/AI/ArrowProjectile.cpp:737` — Registry/list unlink followed within 25 lines by `delete`; check scrub ordering. | `g_processManager.RemoveReference(this, aeCurrentList);`
- **`SAVELOAD_QUARTET_ASYMMETRY`** `src/Oblivion/AI/ArrowProjectile.cpp:1` — Check Save/Load quartet symmetry for MobileObject. | `MobileObject: found=['FinishInitLoadGame', 'Revert'], missing=['GetSaveSize', 'InitLoadGame', 'LoadGame', 'SaveGame']`
- **`UINT16_CHUNK_LEN`** `src/Oblivion/Magic/MagicBoltProjectile.cpp:154` — Narrowing cast to UInt16 on length/size/count; check >64KB overflow. | `*pcount = (UInt16)icount;`

