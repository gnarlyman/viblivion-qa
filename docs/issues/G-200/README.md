# G-200: The game crashed on leaving the tutorial sewers: a lettuce in the world without a collision shape

| Field | Value |
| --- | --- |
| **ID** | `G-200` |
| **Found by** | AI play, session `start_01_001`, 2026-12-26 11:59 (local time) |
| **Domain** | Game Issue (`viblivion`) / Havok, background model loading |
| **Severity** | `CRITICAL` (crash to desktop), intermittent: 1 of 6 exits |
| **Build** | 383, `4c3a7173e0816694a7381715ffb567cf1568fa54` (`integration/obse-native-mods`) |
| **PR relation** | [gnarlyman/viblivion#88](https://github.com/gnarlyman/viblivion/pull/88), open. Merged into `integration/obse-native-mods` as `715235c`, build 385 |
| **Status** | **Fix in #88, not yet verified in long play.** All AI runs are on build 385 since 2026-12-26 15:40. Crash place and the broken object are proven from the dump. How the object came to be is not proven. |

## What happens

A new character finishes the tutorial. At the last gate of the sewers she chooses "Finished - Exit Sewers". The game loads Tamriel around cell `00005E3D` and crashes in the first physics step outside.

## Proven from the dump

Access violation (`0xC0000005`) at `Oblivion64.exe+0x5237fe` (build 383), reading address `0`:

```text
hkContinuousSimulation::collideEntitiesBroadPhaseContinuous +0x2ee   hkContinuousSimulation.cpp:410
hkContinuousSimulation::collide                                      hkContinuousSimulation.cpp:480
hkContinuousSimulation::stepDeltaTime                                hkContinuousSimulation.cpp:585
hkWorld::stepDeltaTime                                               hkWorld.cpp:133
bhkWorld::Update                                                     bhkWorld.cpp:1331
Main::OnIdle                                                         Main.cpp:3033
WinMain                                                              Main.cpp:5989
```

Line 410 is `collidable->getShape()->getAabb(...)`. The shape is null (`mov rax,[rcx]`, `rcx = 0`).

**The object:** one of the lettuces on the ground, node `BASE Clutter\Lettuce01.NIF` at `(51967.7, 87552.4, 316.8)`. The world holds 2,458 rigid bodies. Only two have no shape: this one, and one without an owner that was never in the broad phase, most likely Havok's own fixed body of the world.

**Its body is an empty one.** A second lettuce of the same model lies 29 units away and is fine:

| | Broken lettuce | Good lettuce |
| --- | --- | --- |
| `hkRigidBody` | `0x21c031e8770` | `0x21b7afdeae0` |
| `bhkRigidBody` | `0x21b59a450f0` | `0x21b59a45070` |
| `bhkCollisionObject` | `0x21c032c3650` (flags `0xd`) | `0x21b7b192780` (flags `0xd`) |
| Shape (`+0x28`) | **`0`** | `0x21b7af50d60` |
| Friction, restitution | **`0.5`, `0.4`** | `0.3`, `0.3` |
| Collision layer (low bits of the filter) | **`0`** | `4` (clutter) |
| Broad phase handle | **`0`**, never added | `0x931` |

`0.5`, `0.4`, layer `0` and no shape are exactly what the constructor in `hkRigidBodyCinfo.cpp:14-32` sets. So the body was made from a cinfo that nobody had filled in. It is not a body that lost its shape later.

`hkWorldOperationUtil::addEntityBP` (`hkWorldOperationUtil.cpp:239`) accepts a body without a shape and leaves it out of the broad phase. The step then visits every active body and does not check.

## Where an empty cinfo can come from (not proven)

A clone is made in `bhkRigidBody::CreateClone` / `bhkRigidBodyT::CreateClone` from the cinfo that `bhkRigidBody::CreateCinfo` (`bhkRigidBody.cpp:259`) returns.

1. **The cinfo is published before it is filled.** `CreateCinfo` sets `pInfo = pkInfo` and calls `GetCinfo` afterwards. Anyone else who asks in between gets the defaults. The clones hold `CloneCrit`. `LoadBinary`, `LinkObject`, `SaveBinary` and `KillCinfo` do not, and they use the same `pInfo`.
2. **The source body had no Havok object yet, or no longer.** `CreateCinfo` skips `GetCinfo` when `phkObject` is null and still returns the defaults. That fits a model that is cloned while another thread still links it (`bhkSerializable::LinkObject` → `Init`), or while it is let go.
3. **Less likely:** `bhkWorldObject::CopyMembers` (`bhkWorldObject.cpp:79`) sets a null shape when the clone of the shape fails. Friction and layer would have been copied then.

Two lettuces of one model enter the world at the same moment here, while the loader threads run. Compare [G-197](../G-197/README.md), also a race of the loader threads.

**Suggested first step:** log in `bhkSerializable::CopyMembers` when a rigid body is initialised from a cinfo without a shape: thread, `this`, `phkObject`, and whether `pInfo` existed already. That tells 1 from 2.

**Not a fix by itself:** a null check at line 410 stops this crash, but leaves a lettuce that falls through the ground.

## Reproduction (`Oblivion64.exe` only)

1. Start a new game, or load a save made in the sewers after the Emperor's death.
2. Walk to the last gate of the sewers.
3. Open it and choose "Finished - Exit Sewers".
4. The crash comes within the first moments outside. It does not come every time, so load the save again and repeat.

Seen in 1 of 6 exits on build 383. `start_01_002` went through the same gate from the save below without a crash, and so did `start_03_001` and the three characters of `batch1`.

Saves to start from:

- In the sewers: `E:\ViblivionQA\ai_sessions\_nodes\start_01_002_t00194\save.ess`
- Just before the sewers, in the session that crashed: `E:\ViblivionQA\ai_sessions\_nodes\start_01_001_t03739\save.ess`

## Evidence

- **Dump, full memory (1.69 GB):** `F:\ViblivionQA\dumps\kept\start_01_001\Oblivion64.exe.25888.dmp`
- **Exe and symbols:** `E:\ViblivionQA\builds\obse-wave4-unified-fixes-v5\Oblivion64.exe`
- **Stack again:** `.\.venv\Scripts\python.exe tools\symbolize_dmp.py <dump> <exe>`
- **Session:** `E:\ViblivionQA\ai_sessions\start_01_001` (`shim.log`, `turns.jsonl`; last turn `seq 3754`), exit code `0xC0000005`

## Not yet known

- Whether Retail or `main` can do the same. The code above is the original game's logic, so it may be an original bug that faster loading makes more likely.
- How often it happens.
