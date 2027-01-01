# Crash on fast travel: an unused texture is deleted twice

| Field | Value |
| --- | --- |
| **Domain** | Game Issue (`viblivion`) / Threads, reference counts, textures |
| **Status** | **OPEN.** Crash seen once in a live career. Double free proven from the dump; the partner thread is inferred from the code, not proven. |
| **Crash** | `0xC0000374`, `ntdll.dll+0x117eb5`, build 417 (`b77785ea`), 2027-01-01 10:09 MST, AI session `vanilla_new_good_059` |
| **Dump** | `F:\ViblivionQA\dumps\kept\vanilla_new_good_059\Oblivion64.exe.33824.dmp` (full memory) |
| **Not G-208** | `vibqa crashes` names G-208 only because the address in `ntdll` is the same for every heap failure |

## What the dump shows

- Heap failure record of Windows: type 8, **block not busy** = freed a second time. Block `0x1E09D015750`, header byte `0x80` (free).
- The object is a `NiSourceTexture`, its vtable already back at `NiRefObject`.
- Exact stack (from the failure record):

| Function | Line |
| --- | --- |
| `NiRefObject` scalar deleting destructor | |
| `BSTexturePalette::PurgeUnusedEntryTextures` | `BSTexturePalette.cpp:199` |
| `BSTexturePalette::PurgeUnusedTextures` | `:256` |
| `TES::CleanUpUnusedTextures` | `TES.cpp:3090` |
| `TES::UpdateCurrentGridCell` ← `TES::LeaveInterior` | `:4259`, `:1397` |
| `PlayerCharacter::PositionPlayer` ← `FastTravel` ← `MapMenu::HandleTravelResult` | `PlayerCharacter.cpp:10741`, `:8044`, `MapMenu.cpp:2233` |

- No other thread still has the block on its stack at the moment of the crash.

## Likely cause (from the code)

1. `BSTexturePalette::GetTexture` (`BSTexturePalette.cpp:75-118`) copies the pointer into a local `NiPointer` under `AddCrit`, unlocks, and returns `spTex.GetPointer()`. The local reference is gone before the caller takes its own (`ModelLoader.cpp:6109`, `:6111`, `BSShaderManager.cpp:845`).
2. In that gap the palette holds the only reference. `PurgeUnusedEntryTextures` then sees count 2 (map + its own local), removes the entry and lets the count fall to 0.
3. The loading thread raises the count of the dying texture from 0 to 1 and lowers it to 0 again: the destructor runs a second time.

Same family as **S-46** (a dying object is taken up again, found by code reading only). This would be its first live case. The original game has the same order of steps.

## Direction for a fix

- Let the caller get its reference while `AddCrit` is held (return or fill a `NiPointer`), on all three call sites.

## Steps with the game only

None yet. The crash needs a texture to be looked up by a loading thread in the same moment in which a fast travel cleans up. Situation: on foot out of Vahtacen, then fast travel to Weye after hours of play in one process.
