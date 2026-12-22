# G-146: a persistent NPC listed twice after a load crashes the game on quit

- **Domain:** Game Issue (`viblivion`) / Stability (teardown double free). Vanilla logic; the x64 build's heap catches it.
- **Status** — **Merged** [#127](https://github.com/new-coke/viblivion/pull/127) (`0c4bc86`) plus `a10d3f6`. Prevent duplicate persistent-cell entries after loading a travelling NPC. The follow-up handles the global cell. Build 243 exited cleanly 8/8 times.
- **Effect:** loading a save can put a persistent NPC on his worldspace's persistent list twice. At quit, `~TESWorldSpace` → `TESObjectCELL::ClearRefList` deletes him twice, and the game exits with 0xC0000374 (heap corruption).
- **Trigger:** a persistent NPC is standing in another worldspace (here Imus the Dull `00015D9A`, moved into Anvil's city worldspace) from the one the loaded save has him in (Tamriel).
- **Root cause (line numbers at `04cedf5`):**
  1. Loading rebuilds references from the master file (`TESDataHandler::ConstructObject`, `TESDataHandler.cpp:1376-1415`). Imus goes back onto Tamriel's persistent list, but his parent cell is still AnvilCastleGate.
  2. The save's data then calls `TESObjectREFR::MoveRefToNewSpace` (`TESSaveLoadGame.cpp:6780`). That function takes the "old world" from the parent cell (`TESObjectREFR.cpp:497-501`), so it gets Anvil.
  3. It removes him from Anvil's list, where he isn't, then adds him to Tamriel's list again (`TESObjectREFR.cpp:536-538` → `TESObjectCELL::AddReference`, which doesn't check for duplicates).
- **Fix:** under `#ifdef VIBLIVION`, `MoveRefToNewSpace` takes the old persistent world from the persistent cell the reference is actually listed in.
- **Evidence (`@repro` on `s_repro_idle_long`):**

  | Build | Script | Runs | Result |
  |---|---|---|---|
  | 164 main `04cedf5` | `tpl_imus.txt` | V#11207, V#11213, V#11214 | 3/3 exit 0xC0000374, same stack |
  | 164 | `tpl_steps.txt` (the PR's console steps) | V#11216 | exit 0xC0000374 |
  | 164 | controls | V#11208 (no second move), V#11203 (no load), V#11204 (load `weye.ess`) | exit 0 |
  | 243 fix `424f86f` | `tpl_imus.txt`, earlier `arrowB` save | V#11210, V#11211, V#11215, V#11212 | 4/4 exit 0; Imus still in Tamriel after the load |
  | 244 fork PR #15 `49559b7` | `tpl_imus.txt` | V#11229, V#11230, V#11231 | 3/3 exit 0 |

  - Logging builds: with #15 (build 245, V#11232) Imus is still added twice; with this fix (build 246, V#11233) he is listed once.
  - Regression sweep, 243 vs 164: `s_city_chorrol`, `s_guard_arrest_jail`, `s_door_exit`, `s_death_load`, `s_cell_tour`, `s_keep_leyawiin`. Scores are the same within run-to-run noise (V#11217-11228, reruns V#11234-11239).
- **Related:** [G-125](../G-125/README.md) (macOS quit crash) has the same stack. Fork PR #15 hides this crash at shutdown, but the list still holds two copies during play.
- **Not tested:** Retail, quitting from the main menu, macOS.