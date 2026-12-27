# G-203: Crash on quit while a magic effect still glows on somebody

| Field | Value |
| --- | --- |
| **ID** | `G-203` |
| **Found by** | AI play, session `batch1_good_017` (Elara), 2026-12-26 22:11 (local time) |
| **Domain** | Game Issue (`viblivion`) / Shutdown, magic effects |
| **Severity** | `LOW` (only on quit, the game is saved by then) |
| **Build** | 385, `715235c33aede68facabe5945f325f39ba0b177c` (`integration/obse-native-mods`) |
| **PR relation** | [gnarlyman/viblivion#90](https://github.com/gnarlyman/viblivion/pull/90), open there until it goes upstream |
| **Status** | **FIXED by [gnarlyman/viblivion#90](https://github.com/gnarlyman/viblivion/pull/90), in build 392.** Clean on build 390: `V#15083`. The cause is proven from the dump. Not reproduced by hand yet. |

## What happens

The game is told to quit in Castle Chorrol and crashes at the very end of shutdown.

## Proven from the dump

Access violation (`0xC0000005`) at `Oblivion64.exe+0x311966`, reading address `0x38` with `rax = 0`:

```text
MagicShaderHitEffect::~MagicShaderHitEffect +0x176   MagicShaderHitEffect.cpp:198
ParkDelete                                           Main.cpp:894
ProcessLists::~ProcessLists +0x303                   ProcessLists.cpp:4145
_execute_onexit_table (static destructors)
common_exit
```

- Line 198 is `appMain->GetAudioManager()`, and `pAudioManager` lies at offset `0x38` of `Main`.
- `Main.cpp:5478-5480` has deleted `appMain` and set it to 0 before.
- `g_processManager` (`ProcessLists.cpp:4294`) is a global object. Its destructor runs after that, and deletes the hit effects that are still in its list.

So any hit effect with a shader that is still in the list at quit leads here.

## Fix idea

- In the destructor: ask for the audio manager only while `appMain` exists. `tes->RemoveTextureImage` two lines below needs the same check for `tes`.
- Or empty the hit effect list of `g_processManager` before `delete appMain`.

## Reproduction (`Oblivion64.exe` only, not tried yet)

1. Load any save next to an NPC. Click the NPC in the console and enter `pms 000852FE 60`.
2. Enter `qqq` while the NPC still burns.
3. Expected by the code above: a crash (`0xC0000005`) instead of a clean end.

## Evidence

- **Dump, full memory:** `F:\ViblivionQA\dumps\kept\batch1_good_017\Oblivion64.exe.2868.dmp`
- **Exe and symbols:** `E:\ViblivionQA\builds\obse-wave4-unified-fixes-v6\Oblivion64.exe`
- **Stack again:** `.\.venv\Scripts\python.exe tools\symbolize_dmp.py <dump> <pdb>`

## Not yet known

- Which effect it was and on whom.
- Whether Retail crashes as well. The code is the original game's.
