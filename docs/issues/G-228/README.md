# Access violation in BSFaceGenModel::ApplyCoordinateToExistingMesh while a vampire's face is aged

**Class:** Game Issue (crash, FaceGen / vampirism). Owner: agy.

**Seen once:** `batch1_knight_227`, build 415 (`qa-live-rc13`, `e260a941`), 2027-01-01 12:34:15 MST, game process 8816 after many hours in one process (20 saves loaded in game, 6,472 cell loads, 2.9 GB private). Urzara opened "Wood Door to Bloodcrust Cavern"; the crash came while that cell loaded with its vampires.

**Crash:** 0xC0000005, read of address 0x2E at `Oblivion64.exe+0x24aa02`, `BSFaceGenModel::ApplyCoordinateToExistingMesh+0xad2`.

```
BSFaceGenModel::ApplyCoordinateToExistingMesh+0xad2   BSFaceGenModel.cpp:1138
TESNPC::SetAge+0x363                                  TESNPC.cpp:1591
TESNPC::SetVampirismEffect+0x1ae                      TESNPC.cpp:2105
(Actor.cpp:1824, Character::ApplyVampirismEffect)
VampirismEffect::Start+0x6b                           VampirismEffect.cpp:33
ActiveEffect / MagicTarget / Actor.cpp:4976 / TESObjectCELL.cpp:4083 / ProcessLists.cpp:3745
```

**Registers:** `rax = 0xE`, `rcx = rdi = 0x1C18B7B0B70`. The bytes at the crash are `mov rax,[rdi]; mov edx,1; mov rcx,rdi; call [rax+20h]` in a loop over `[rbx+48h]`: a call through the function table of an object whose first word is 0xE. That reads like an object that was freed already or overwritten. Which object it is has not been worked out.

**Dump:** `F:\ViblivionQA\dumps\kept\batch1_knight_227\Oblivion64.exe.8816.dmp`, symbols `E:\ViblivionQA\builds\qa-live-rc13\Oblivion64.pdb`.

**In-game steps:** not reproduced yet. To try: load near Bloodcrust Cavern, go in and out of it repeatedly (any place with vampires), in a long session.

The career went on by itself from its last save.
