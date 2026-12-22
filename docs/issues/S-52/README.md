# S-52: Fixed `MAX_PATH` (`char[260]`) Stack/Global Buffer Overflows in `Main::Swap`, `WinMain`, and `Main::LoadPluginsFromFile`

- **Domain:** Game Issue -> Stack & Global Buffer Overflow (`PB-004`)
- **Severity:** HIGH
- **Location:** `src/Oblivion/Misc/Main.cpp:3816, 3967, 4806-4831, 7030-7036`
- **PR Relation:** Overlaps open PRs `#71`, `#146`, `#147`, `#148` (still present)

## Root Cause
1. `Main::Swap()` (`Main.cpp:3967`) runs unbounded `sprintf(acBuffer, "%s%03d", sCameraPathDir.uValue.str, iCameraPathTake.uValue.u)` into `char acBuffer[MAX_PATH]` (260 B), while `setini` (`TESScriptFunctions.cpp:6186`) allows 511-char INI strings and `Oblivion.ini` allows 255-char strings.
2. `WinMain` (`Main.cpp:4814-4831`) and `Main::LoadPluginsFromFile` (`Main.cpp:7031-7035`) `strcat` `"\\My Games\\Oblivion\\Oblivion.ini"` (+31 B) and `"\\Oblivion\\Plugins.txt"` (+21 B) onto `SHGetFolderPathA` outputs inside 260-byte `char[0x104]` buffers.

## Proposed Fix
Replace `sprintf`/`strcpy`/`strcat` on path buffers in `Main::Swap`, `WinMain`, `Main::LoadPluginsFromFile` (and sibling `ScreenShot::TakeScreenShot`) with `snprintf` checks that fail gracefully when the combined path exceeds buffer capacity.

- **Audit Unit / Packet:** `AU-0-3-2` / `PKT-au032-06` (`origin/main` @ `81c0ecd`, Tier-0 direct `Gemini Carbon (High)`, Playbook `v1.3`)
- **PR Relation:** `OVERLAPS_OPEN_PR(#71, #146, #147, #148)_STILL_PRESENT`
