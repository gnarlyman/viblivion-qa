# S-38: Un-Canceled `QueuedHelmet` Raw `BipedAnim*` UAF When Loaded NPC Unloads 3D (`Set3D(0)` / `SetBiped(0)`)

| Field | Value |
|---|---|
| **ID** | `S-38` |
| **Domain** | Game Issue (`viblivion`) / Teardown & Raw Pointer Lifetime |
| **Rule / Axes** | `PB-002` (`TEARDOWN_ORDER`, `RAW_PTR_LIFETIME`, `CONCURRENCY_LOCKFREE`) |
| **Severity** | `CRITICAL` |
| **PR Relation** | `NONE` |
| **Status** | **OPEN_REPRO_DEFERRED** — 2 attempts (`vib_run_13842` same-tick `Disable`, `vib_run_13845` `Update3D` / `@wait 1f` `Disable`, both `--guard-heap 1`, exited `0` cleanly with 0 script/ref errors); likely needs 2-core affinity `0x3` or cold/uncached helmet streaming. |

## Summary & Static Proof
`bLoadHelmetsInBackground` defaults to `true` (`BipedAnim.cpp:459`). When an already-loaded NPC equips a helmet (`BipedAnim.cpp:1330-1333`), `ModelLoader::QueueHelmet` (`ModelLoader.cpp:4802-4815`) stores raw `BipedAnim* pBipedAnim` inside a top-level `QueuedHelmet` registered in `pQueuedHelmetMap`. If the NPC subsequently unloads its 3D (`TESObjectREFR::Set3D(0)` at `TESObjectREFR.cpp:3612, 3646-3649` via `Disable()`, cell unload, `Resurrect`, or OBSE `Update3D`), `Character::SetBiped(0)` deletes `pBiped`, while `Set3D(0)` takes `UnClone3D(this)` (`HasTemp3D() == false`) and `BipedAnim::~BipedAnim()` (`BipedAnim.cpp:514-517`) fails to cancel `pQueuedHelmetMap`. The uncanceled `QueuedHelmet` dereferences freed `pBipedAnim` on `IOManager` (`QueuedHelmet::Run` / `CheckFinished`) and Main Thread (`QueuedHelmet::PostProcess`). Unequipping the helmet mid-load also nulls `object[1].pParent` without cancelling `QueuedHelmet`, crashing at `BipedAnim.cpp:1816`.

## Chronological Witness (`T0..Tk`)
- `T0` (`BipedAnim.cpp:1332`, `ModelLoader.cpp:4804-4808`): `QueueHelmet` registers `QueuedHelmet` with raw `BipedAnim* pBipedAnim`.
- `T1` (`TESObjectREFR.cpp:3612`, `Character.cpp:506`): `Set3D(0)` -> `SetBiped(0)` deletes `pBiped` without cancelling `pQueuedHelmetMap`.
- `Tk` (`ModelLoader.cpp:3597, 4011, 3007`): `QueuedHelmet::Run`, `CheckFinished`, or `PostProcess` dereferences freed `pBipedAnim` (`0xC0000005`).

## Stage-4 Runtime Proof Plan (Standalone `Oblivion64.exe`)
- Run `Oblivion64.exe --guard-heap 1`, equip an uncached helmet on a loaded NPC (`<ref>.EquipItem 000229A0`), immediately call `<ref>.Disable`, and advance 2-5 frames.
- **Confirming Oracle:** `0xC0000005` AV in `QueuedHelmet::Run` / `CheckFinished` / `PostProcess`.

- **Audit Unit / Packet:** `AU-0-1-1` / `PKT-au011-02` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
