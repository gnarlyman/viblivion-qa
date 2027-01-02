# The player is thrown out of the world while walking: 4.6 million units a frame, and a crash when the land runs out of cell numbers

**Class:** Game Issue (physics, `bhkCharacterController` suspected; root cause open). Second fault: null pointer in `TES::LoadGridCell`.
**Seen:** `vanilla_new_evil_124` (Veyrala), build 415 (`e260a941`), 2027-01-02 04:29, Realm of Boethia (cell `0009ABA8`). Access violation at `Oblivion64.exe+0x164ea0`.
**Dump:** `F:\ViblivionQA\dumps\kept\vanilla_new_evil_124\Oblivion64.exe.21200.dmp`

## What happened
Running over open ground, no enemy near, full health, no blow, nothing cast.

| Frame | Position | |
|---|---|---|
| 6060774 | (2805, -6206, 251) | running, about 6 units a frame |
| 6060786 | (2846, -6144, 271) | last normal place |
| 6060788 | (656733, 9338623, 648042) | thrown |
| 6060790 | (1190736, 16970096, 648040) | |
| 6060806 | (3582781, 51155000, 648036) | about 1.8 million units a frame from here on |
| 6060842 | (9330470, 133295616, 648028) | last before the crash |

The direction stays the same, and health does not change. The run went to (41, 62), the throw to (0.07, 1.00). So it is not the run made faster. The height jumps by 648,000 once and then only sinks by 0.2 a frame.

## The crash
Each frame a new 5x5 grid of cells is made. The last cell number is 0x7FFF, at 134,213,632 units. Beyond that `TESDataHandler::GetCellFromCellCoord(..., 1)` returns 0, and `TES::LoadGridCell` calls `pcell->SetHasTempData(true)` on it without a look (`TES.cpp:3204` on `origin/main` `4b5297a4`, 3207 in build 417 `b77785ea`). So 417 and `main` have it too.

Stack: `TESObjectCELL::SetHasTempData` < `TES::LoadGridCell` (TES.cpp:3211) < `TES::GridArrayLoad` (3918) < TES.cpp:4230 < `Main`.

## Not known
- What threw Veyrala. The next session (build 417) ran over the same ground from the save before it, and nothing happened. So there is no sure way to repeat it yet.
- A check for null there only turns the crash into a character lost in the void. The throw is the fault to find. The dump still holds the character controller's speed and contacts.

Nearest save before it: `E:\ViblivionQA\ai_sessions\_nodes\vanilla_new_evil_124_t08015`. Every frame's keys: `E:\ViblivionQA\ai_sessions\vanilla_new_evil_124\shim.log` (last 60 KB).
