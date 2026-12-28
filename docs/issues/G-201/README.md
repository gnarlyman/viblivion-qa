# G-201: Crash while a helmet loads for a character that is already gone

| Field | Value |
| --- | --- |
| **ID** | `G-201` |
| **Found by** | AI play, session `batch1_good_010` (Elara), 2026-12-26 18:04 (local time) |
| **Domain** | Game Issue (`viblivion`) / Background model loading, use after free |
| **Severity** | `CRITICAL` (crash to desktop), intermittent |
| **Build** | 385, `715235c33aede68facabe5945f325f39ba0b177c` (`integration/obse-native-mods`) |
| **PR relation** | [gnarlyman/viblivion#63](https://github.com/gnarlyman/viblivion/pull/63), open there until it goes upstream |
| **Status** | **FIXED by [gnarlyman/viblivion#63](https://github.com/gnarlyman/viblivion/pull/63), in build 392.** Clean on build 386, 389: `V#15025`, `V#15053`, `V#15054`, `V#15056`. The use after free is proven from the dump. It is the crash that [S-38](../S-38/README.md) predicted from the code. Which event freed the object is not proven. |

## What happens

Elara walks through the wilderness between Cheydinhal and the Imperial City. She has just killed a wolf and goes on. The game crashes about 20 minutes into the session.

## Proven from the dump

Access violation (`0xC0000005`) at `Oblivion64.exe+0x10062f` (build 385) on a loader thread, not on the main thread:

```text
BipedAnim::LoadHelmetFaceGen +0x6f                 BipedAnim.cpp:445
QueuedHelmet::Run                                  ModelLoader.cpp:3619
BSTaskManagerThread<__int64>::ThreadUpdate         IOManager.cpp:101
BSTaskThreadProc                                   BSTaskManager.cpp:20
```

Line 445 calls `pmodel->GetModel()`. `pmodel` is `object[1].pPart` of the `BipedAnim`, and its value is `0x3eaaa87a00000007`: no pointer.

- The task (`QueuedHelmet`, `0x200018b6cb0`) is intact and still points to its `BipedAnim` at `0x1ff408fd8a0`.
- **That memory belongs to something else now.** All of it is a list of pairs, a small whole number and a float between 0 and 1 (`7, 0.215`, `5, 0.105`, `1, 0.167` and so on). There is no body part left in it.

So the `BipedAnim` was deleted, its memory was given out again, and the task ran afterwards.

## Cause (from the code, see S-38)

`ModelLoader::QueueHelmet` keeps a raw `BipedAnim*` in the task. When the character loses its 3D (`Set3D(0)` → `SetBiped(0)`), the `BipedAnim` is deleted, but the helmet task in `pQueuedHelmetMap` is not cancelled.

`BSFaceGenManager` and the other body parts are not affected in the same way: their tasks hang under the queued reference, which `UnClone3D` cancels.

## Suggested fix

Cancel the entry in `pQueuedHelmetMap` when the `BipedAnim` is deleted (`BipedAnim::~BipedAnim`), and wait if the task is running at that moment. Cancelling alone leaves a gap: `QueuedHelmet::Run` checks `GetTaskCanceled()` once and then uses the pointer.

## Reproduction (`Oblivion64.exe` only)

No reliable steps yet. It needs a character with a helmet that comes into view, puts the helmet on and disappears again before the helmet has loaded.

1. Load a save in the wilderness, on foot, away from towns.
2. Walk or ride quickly along roads with patrols, bandits or marauders, so that characters with helmets load and unload all the time.
3. The crash comes at a random moment.

Two direct attempts for S-38 (disabling a character right after `EquipItem`, `--guard-heap 1`) did not crash. The helmet was probably loaded too fast. A slow disk or a helmet that was never loaded before makes the gap longer.

Save to start from: `E:\ViblivionQA\ai_sessions\_nodes\batch1_good_010_t04851\save.ess`

## Evidence

- **Dump, full memory (1.68 GB):** `F:\ViblivionQA\dumps\kept\batch1_good_010\Oblivion64.exe.740.dmp`
- **Exe and symbols:** `E:\ViblivionQA\builds\obse-wave4-unified-fixes-v6\Oblivion64.exe`
- **Stack again:** `.\.venv\Scripts\python.exe tools\symbolize_dmp.py <dump> <pdb>`
- **Session:** `E:\ViblivionQA\ai_sessions\batch1_good_010`, last position `(70391, 65114, 2477)` in cell `00005EDE`

## Not yet known

- Whose helmet it was, and what removed the character.
- Whether Retail can do the same. The code is the original game's, so it is likely an original bug.

## Seen again

2026-12-27 09:07, `batch1_neutral_038` (Veyra), build 385, the same place `Oblivion64.exe+0x10062f`. Dump: `F:\ViblivionQA\dumps\kept\batch1_neutral_038\Oblivion64.exe.4388.dmp`. Build 392 has the fix (`93af3ead`), and all three characters play on it since 09:10.

## Not in build 396 (`qa-live-rc2`, `0a89ea38`), certified 2026-12-27 17:33

Build 396 was made without draft PRs, and [#63](https://github.com/gnarlyman/viblivion/pull/63) is still a draft. Builds 392 and 393 have the fix, 396 does not:

| Build | Longer added lines of `93af3ead` found in the source |
| --- | --- |
| 393 (`d5e05832`) | 40 of 40 checked |
| 396 (`0a89ea38`) | 12 of the same 40 (common lines such as `#ifdef` guards and prefixes match anyway) |

The careers move to the certified build by themselves at their next session, so this crash can come back there. It has not been seen on 396 so far. A crash of this kind on 396 is this issue, not a new one.

## Promoted to Ready & certified in Build `#397` (`qa-live-rc3`, `94a45be0`, 2026-12-27)

- Rebased [gnarlyman/viblivion#63](https://github.com/gnarlyman/viblivion/pull/63) (`fix/wave3-modelloader-shutdown-helmet`, `bf08e044`) onto `stack:threading-render` (`fix/g209-openal-shutdown-condvar`), marked it **Ready** (`needs-verification` replaced by `stack:threading-render`, `qa-soaking`; `lint.py` `0` problems in 4 files), and merged into `integration/qa-live` (`94a45be071167e8ada5e288dbaed82449fb34793`).
- Built, staged (`E:\ViblivionQA\builds\qa-live-rc3\Oblivion64.exe`), `pe-audit` verified (`ok: true`), and registered as **Build `#397`** (`qa-live-rc3`).
- Smoke runs passed: `s_look_around` (`V#15434`, `status=ok`, `exit=0`, `clean_quit=true`, `11/11` shots, `0` ref/script errors) and `s_npc_brawl --guard-heap 1` (`V#15435`, `status=ok`, `exit=0`, `clean_quit=true`, `9/9` shots, `0` ref/script errors).
- Published `Build #397` (`qa-live-rc3`) to `E:\ViblivionQA\ops\certified_build.json` (replacing `396`) so `batch1` careers keep the `G-201` fix on rollover.
