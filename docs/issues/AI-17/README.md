# AI-17 A barred gate drew the walker back despite an alternate passage

_Formerly H-206._

**Harness / QA Runner. Fixed locally on build 135, game revision 5a9f1a0.** All rows refer to the New Game tutorial. The gate is expected to be blocked. No port defect is inferred.

## What failed

Sonnet in `NG_reference_03` received the Amulet on turn 13 and Baurus' Key on turn 19. The class confirmation on turn 24 finished character creation. The pathgrid led to a locked iron gate on turns 34, 42 and 54. Turn 41's inventory search confirmed the key. Activating the gate produced the message below. Searching the prose guide for “Baurus key Sanctum gate after Emperor dies” returned the ambush paragraph, before the solution. Activating the same gate again and returning to Baurus made no progress. Stopped after 67 decisions ($0.977111).

![The gate refused to open on turn 43](barred.png)

## What the framework learned

* When a locked gate obstructs the approach, remember the direction of approach in the current area. Try an alternate path. Allow a short gap between two aligned sections of an indoor corridor if one is a dead end and the original graph has become disconnected. Keep the inferred link away from the obstruction. The graph on disk stays unchanged. A candidate route still needs ordinary movement and collision checks. The agent can try the gate itself and return from the other side.
* A live result outside the short nearby list can be addressed directly while still present. Match a live identifier exactly. A named spawn or an expired survey grants no action. The query result and the walker share the projected route.
* Supply the mapped lock's key from the placed reference and check the exact inventory identifier and positive count. A partial read cannot prove absence. The map does not establish that the key will work. Require the actual interaction to establish that.
* A search includes a following short paragraph when both fit within 600 characters. An explicit page request stays exact. The tutorial summarizes the [TESGuides scene](https://tesguides.com/tes4/walkthru/tutorial.htm), [SuperCheats passage](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/tutorial) and the observed two interactions below. There are no quest conditions, named rooms or input sequences in the navigation code.

## Retest

`NG_gate_probe01` was interrupted by a DLC notice. Starting at `NG_reference_03_t00439`, `NG_gate_probe02` reached the wooden door. [NG_gate_probe03](probe.png) opened it but ran out of prescribed actions at a confirmation. `NG_gate_probe04` completed the transition. The judge rejected these external controls.

From that same model checkpoint, `NG_reference_04` took the alternate passage on turns 5 and 6, then returned to search for a key already carried. Stopped after 27 decisions ($0.416365). This was before identifying the key by reference and distinguishing the door from the grate in the guide.

**Independent Sonnet continuation.** `NG_reference_05` received pages 13 and 14 on arrival at the saved gate. Turn 1 followed the alternate corridor to the wooden door. Turn 2 received the matching carried key in the observation and used it. The game confirmed success and removed the key. Turn 6 put the floor grate under the crosshair. Turn 7 activated it and reached the Sewers, cell `000272F2`, at 80 HP. The first checkpoint there is `NG_reference_05_t00091`. This is an interior transition. The exterior verdict has its own judge.

![The door consumed the key](unlocked.png)

![The floor grate beyond the wooden door](grate.png)

![After entering the Sewers](sewers.png)

The automated controls in `test_play_vision.py`, `test_play_world.py` and `test_play_walkthrough.py` include a route with no bypass, a different floor, the reverse direction, expired and static targets, zero or unknown key counts, page boundaries and a search without a result.
