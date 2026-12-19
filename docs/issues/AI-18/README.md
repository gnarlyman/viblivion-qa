# AI-18 An elevated target made the walker run into a wall twice

_Formerly H-207._

**Harness / QA Runner. Fixed locally on build 135, game revision 5a9f1a0.** The problem was reproducible in the harness. No evidence implicates the port.

## Failure in the Sewers

`NG_reference_05` requested a path to the Gate to City Isle on turn 20. The 174-point sewer pathgrid had a route ending at (3830, 2048, 6894) near the paired door landing. After climbing the stairs and activating a different local gate on turn 26, the model inferred from an earlier message that the way was still sealed. It tried a nearby object labelled Gate, reference `0006B8D4`, on turns 30–32. The game had supplied its type as an activator. This did not establish that the object controlled another gate.

Its pivot was at height 7008, 114 above the closest floor node. This was just over the 110-unit goal tolerance. A plan with no waypoints silently became a direct walk. Turn 31's `go_to` and turn 32's `travel option=1` selected the same live reference. Both exhausted three unsticking moves. The second attempt changed position by only 0.18 units. Returning to the actual exit on turn 33 succeeded.

![Wall at the end of the second stuck attempt](wall.png)

## Regression check

Use a nearby floor point within reach of an elevated fixture. Keep using the live object for final aim. The new plan from the recorded turn 31 endpoint includes six floor waypoints. Remember an exhausted walk across different verbs while the driver, target and surroundings remain unchanged. A new position, a moved target, activation, leaving the area or expiry allows a fresh attempt.

The isolated external replay `NG_wall_probe01` loaded `NG_reference_05_t00254`, opened the local gate and started the approach at (374.9, 1695.9, 6891.8). The model's original approach began at (374.9, 1695.9, 6891.9). With the shared correction the walker acquired `0006B8D4` in 42 steps and 416 frames with zero unsticking moves. The following survey approach confirmed that reference again. This is an assisted navigation check. It grants no tutorial credit.

![Same target reached, turn 5](gate.png)

To repeat the [fixed actions](walk.json) from the saved node on this host, run the following with available host capacity. Check `events.jsonl` for an `arrived` result and the exact target on turns 5 and 6. Merely running the list cannot establish success.

```powershell
$env:VIBQA_SHIM_DLL='E:\ViblivionQA\shims\play_new_game\vib_sdl2_shim.dll'
.\.venv\Scripts\python.exe -m vibqa.cli play start --build-id 135 --goal new_game --from-node NG_reference_05_t00254 --driver mock --mock-plan fixed_list --mock-file docs/issues/AI-18/walk.json --max-turns 7
```

`tests/test_play_vision.py` checks an elevated fixture against the old unconnected goal, a distant floor, a living actor, and a retry under another verb after no movement.

The exact command above was repeated as `NG_wall_control02`. Both actions reached `0006B8D4`. Turn 5 again took 42 steps and 416 frames. The mock control stopped at its turn cap, cost $0 and had an unverified tutorial verdict.
