# G-206: Three menu crashes in development builds, each gone in the next build

| Field | Value |
| --- | --- |
| **ID** | `G-206` |
| **Domain** | Game Issue (`viblivion`) / UI, built-in MenuQue |
| **Status** | **FIXED** by the next build each time. Kept here so that `vibqa crashes` has an issue for these places. |

| Run | Build | Scenario | Crashed at | Clean afterwards |
| --- | --- | --- | --- | --- |
| `V#14054`, 2026-12-24 15:04 | 363 | `s_menuque_hud_status_bars` | `Oblivion64.exe+0x28a0b8`, `Tile::GetOrCreateValue` (`Tile.cpp:1881`), from `InventoryMenu::UpdateList` | `V#14055` (364), and 366, 368 |
| `V#14056`, 2026-12-24 15:18 | 364 | `s_menuque_link_and_hotkeys` | `Oblivion64.exe+0x289f80`, `Tile::GetFloat` (`Tile.cpp:354`), from `InterfaceManager::Idle` | `V#14058` (365), and 366, 368, 378 |
| `V#14732`, 2026-12-25 20:36 | 370 | `s_usecase_conflict_tqp_720p` | `Oblivion.exe+0x7e7c78`, `VulkanDevice::ApiReset` (`VkFront.cpp:201`): not a menu crash, but [G-207](../G-207/README.md) | `V#14734` (371), and 374 |

The first two were calls on a tile that does not exist.

**Dumps:** `F:\ViblivionQA\dumps\Oblivion64.exe.26844.dmp` and `.28752.dmp` (will be rotated out), `C:\Users\mschon\AppData\Local\CrashDumps\kept\vib_run_14732`
