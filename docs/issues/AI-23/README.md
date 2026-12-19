# AI-23 Exit search missed linked doors and repeated the same route

_Formerly H-212._

**Harness / QA Runner. Fixed locally in the map query and progress detector on build 135, game revision 5a9f1a0.** This issue concerns route selection and detection. It does not establish that every pathgrid edge is walkable.

At decision 202 of `NG_full_02`, the model searched for “exit door” in Natural Caverns. The name search returned nothing. A subsequent query for “door” included the correct door, the return route and a local Stick Fence Gate. Sonnet chose the local gate and then spent much of the run trying to reach a Pull Rope. The route switched back and forth between points hundreds of units apart. A check for repeats within a small radius missed this.

At turn 240 the player was facing a wall. From turns 227 through 264, 24 of the 38 decisions reported movement timeouts. Stopped after decision 264 for $4.520413. The forced stop is a **failed** end-to-end run. The driver and game exited, the sandbox was removed and the original trace and checkpoints remain. In the earlier checkpoint branch `NG_reference_01`, activation of the onward door on turn 79 reached Imperial Subterrane without activating that rope or gate.

![NG_full_02 turn 240 during the oscillation](wall.png)

## Checks

* Replayed the original query against its saved observation and the cached master-file index. It now returns the live Door to Imperial Subterrane (`0003816C`) first, followed by the Wood Door to Imperial Substructure (`0003816D`) labeled as the return route. The local gate is absent. Searching “door” still includes it. An exit is a mapped connection to another area. Its current accessibility still needs verification.
* Replay of the recorded model turns through the new progress detector first flagged the repeated route to `000521E7` at decision 238, after three direct approaches and one travel by survey index. It also flagged decisions 252 through 255. The guard compares the live reference selected before movement, allows a detour and checks for repeated endpoints after four consecutive timeouts. Eight matching attempts count as a stall. This trace exercised the warning only.
* `test_play_world.py` checks return routes, static and live doors, and unpaired landings. `test_play_progress.py` covers mixed travel actions, changing survey indices, genuine progress and a temporary detour. `test_play_walkthrough.py` checks the search that had produced a paragraph from the preceding area.

The private offline checks use form IDs to identify the affected records. The driver gets a general exit query, a route warning and a searchable walkthrough. It still chooses the destination and approach.

## Fresh retest

In continuous `NG_full_03`, turn 87 queried “exit” on arrival in Natural Caverns. It returned the onward door and the return door. On turn 88 Sonnet chose the onward door. It reached the target on decision 103. The game received Activate on decision 104, changed from `000380BD` to `00022288` and returned to gameplay with 55.08 HP in Imperial Subterrane. Checkpoint `NG_full_03_t01369` passed the file hash and unassisted lineage checks. This run used the revised walkthrough as well as the new exit search. It does not isolate their individual effects.

![Door to Imperial Subterrane on decision 103](exit.png)

![Checkpoint after entering Imperial Subterrane](crossed.png)
