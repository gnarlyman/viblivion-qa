## EVIDENCE_PACKET: PKT-w81c4hpa-06

### Block 1: Header & Deduplication Metadata
- **Packet ID:** `PKT-w81c4hpa-06`
- **Merged Stage-1 Leads:** `["w8_1c4_hpa-L15"]`
- **Playbook Rule & Axes:** `PB-012` (`BUFFER_ARITHMETIC`, `RAW_PTR_LIFETIME`)
- **Primary Location & Symbol:** `src/Oblivion/AI/HighProcess.cpp:3087-3131` (`HighProcess::ProcessClearMountPosition`)
- **Impact Class:** `STATE_CORRUPTION`
- **`pr_relation`:** `NONE` *(Untouched by PR `#115`/`fork#16`; no existing `G-*`/`S-*` tracks `ProcessClearMountPosition`.)*

### Block 2: Defect Claim & Violated Engine Invariant
Stack-allocated `NiPoint3` vectors MUST be initialized before arithmetic use because Gamebryo's `NiPoint3::NiPoint3()` default constructor (`Win32/NiPoint3.inl:67-69`) leaves `x`, `y`, and `z` completely uninitialized. `HighProcess::ProcessClearMountPosition` declares `NiPoint3 dir;` at line `3089` and **never assigns to it on any path**, yet when `DidPathingFail()` is true (`3107`), line `3111` computes `offset = dir * 1000.0f;` and adds it to `actloc`, feeding uninitialized stack garbage / `NaN` / `±Inf` into `pHorsePoint` (`3124`), `SetupPathFinding` (`3125`), and `MoveActorTowardsGoal` (`3128`).

### Block 3: Verbatim Primary & Multi-Hop Code Slices

1. **Primary defect (`src/Oblivion/AI/HighProcess.cpp:3087-3131`):**
```cpp
void HighProcess::ProcessClearMountPosition(Actor* apActor)
{
    NiPoint3 dir;
    if (fTalkTimer > 12.0f)
    {
        EndMoveMessage(apActor);
        apActor->InitiateDoNothingPackage();
        NiPoint3 point = apActor->GetaPointOnThePathGrid(apActor->GetLocationOnReference(), apActor->GetParentCell(), 1, 0, 0);
        apActor->SetPosition(point);
        return;
    }
    if (bCompleteMovement)
    {
        if (apActor->IsMountPointClear())
        {
            EndMoveMessage(apActor);
            apActor->InitiateDoNothingPackage();
            return;
        }
        NiPoint3 pointB;
        if (DidPathingFail())
        {
            NiPoint3 actloc = apActor->GetLocationOnReference();
            NiPoint3 offset;
            offset = dir * 1000.0f;
            NiPoint3 loc;
            loc.x = offset.x + actloc.x;
            loc.y = offset.y + actloc.y;
            loc.z = offset.z + actloc.z;
            pointB = loc;
        }
        else
        {
            pointB = HighProcess::ComputeRandomPoint(apActor->GetLocationOnReference(), 1000.0f, 1000.0f);
            pointB = apActor->GetaPointOnThePathGrid(pointB, apActor->GetParentCell(), 0, 1, 0);
            if (pointB == apActor->GetLocationOnReference())
                pointB = apActor->GetRandomPointOnThePathGrid(pointB);
        }
        pHorsePoint = pointB;
        if (SetupPathFinding(apActor, pointB, apActor->GetParentCell(), apActor->GetWorldSpace()))
        {
            SetActorsAnimation(apActor, 0x101);
            MoveActorTowardsGoal(apActor, pPathSystem->GetCurrentLowTargetCoord(), pPathSystem->GetCurrentLowTargetCell(), pPathSystem->GetCurrentLowTargetWorld(), 30.0f);
            this->fTalkTimer += appTimer.GetSeconds();
        }
    }
```

2. **`NiPoint3::NiPoint3()` leaves `x, y, z` uninitialized (`src/Gamebryo2.0/CORELIBS/NiMain/Win32/NiPoint3.inl:67-70`):**
```cpp
inline NiPoint3::NiPoint3()
{
}
```

3. **Reachable caller dispatch (`src/Oblivion/AI/HighProcess.cpp:8152-8154`):**
```cpp
                case 39:
                    ProcessClearMountPosition(apActor);
                    break;
```

### Block 4: Complete Sink / Caller / Lock Audit Matrix
| Hop Role | Symbol & `file:lines` | Clears / Guards State? | Exact Observation |
|---|---|---|---|
| Caller | `HighProcess::Update` (`HighProcess.cpp:8152-8154`) | `N/A` | Live dispatch (`case 39`) when a horse clears its obstructed mount point. |
| Ctor | `NiPoint3::NiPoint3()` (`NiPoint3.inl:67-69`) | `NO` | Empty body; leaves `x`, `y`, `z` uninitialized on the stack. |
| Sink | `HighProcess::ProcessClearMountPosition` (`HighProcess.cpp:3089, 3107-3125`) | `NO` | Multiplies uninitialized `dir` by `1000.0f` and writes result to `pHorsePoint` and `SetupPathFinding`. |

### Block 5: Step-by-Step Chronological Trigger Witness (`T0..Tk`)
- **T0:** An actor attempts to mount a horse whose mount point is obstructed (`!apActor->IsMountPointClear()`), causing the horse to run procedure `39` (`HighProcess::ProcessClearMountPosition`).
- **T1:** Initial pathing to the random pathgrid point fails (`DidPathingFail() == true`) while `bCompleteMovement == true` and `fTalkTimer <= 12.0f`.
- **T2 (Fault):** Line `3111` evaluates `offset = dir * 1000.0f` using uninitialized stack memory in `NiPoint3 dir`, storing arbitrary garbage / `NaN` / `±Inf` into `pHorsePoint` and feeding it into `SetupPathFinding` (corrupting horse navigation or producing `NaN` coordinates in pathfinding).

### Block 6: Sibling & Ripple-Surface Inventory
- **Horizontal Siblings:** `LowProcess::ProcessClearMountPosition` (`LowProcess.h:128`) is an empty base virtual stub; `HighProcess::ProcessClearMountPosition` is the sole implementation.
- **Sink Call-Site Siblings:** None; `dir` was presumably intended to be computed from the horse's facing vector or `ComputeRandomPoint` before multiplication.

### Block 7: Best Counter-Arguments & Open Uncertainties for Stage-3 Review
- **Counter-argument 1 (Severity / crashability):** Feeding `NaN` or huge floats into `SetupPathFinding` typically causes `SetupPathFinding` to fail (returning `false`) and keeps the horse stuck until `fTalkTimer > 12.0f` teleports it to the pathgrid (`3090-3096`), rather than causing a deterministic memory-safety crash — so Stage 3 may appropriately rate this `LOW`/`MEDIUM` `STATE_CORRUPTION` (uninitialized stack read / UB / NaN propagation into pathfinding).
