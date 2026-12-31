**Class:** AI Play Issue (missing ability). `batch1_neutral_171`, build 408, Milchar, Chatterhall (`0001032D`).

## What happens
"The Coming Storm" wants the Amulet of Disintegration. It lies in the Diligence Crux `0001904B`, which says "It's frozen shut." until a puzzle is solved with the Ritual Torch `00018D96`. The torch can only be **held** (the game's grab key), and no action of ours holds a thing. The planner says so itself ("The Ritual Torch must be physically grabbed and held") and gives up.

## How the game solves it (scripts in Oblivion.esm)
- `SE11brazierTriggerSCRIPT`, `...02`, `...03`: when `SE11c2aTorchWidgetREF` touches the trigger at a brazier, its flame burns for 10 seconds.
- Three flames at once set `SE11.c2aFlameDoOnce` and unlock the chest.
- So: aim at the torch, keep grab held, carry it through the three braziers in one walk of under 10 seconds from the first to the last, let go.

## Wanted
One action "carry <thing> to <places>", with the places from the triggers that name the thing in their script. No list of refs.

Until then the quest should be left alone without tries at the chest (see the issue on refusals of chests).

## Until there is such an action
The guide of "The Coming Storm" says that the chest cannot be opened with what a character can do now. Without that `batch1_neutral_171` to `_173` came back to the torch again and again.

## Done (not verified live)
Action `carry <ref>` (`play/nav/carry.py`): the triggers that wait for a thing are read from the scripts, the route is planned before the grab. In labs with the new shim 3 of 3 runs lit all three braziers on the first try (`lab_carry23`-`25`), with the old shim 0 of 3 (`26`-`28`).

Found on the way, and fixed in the same PR, because each made the hand let go:
- a full garbage collection of 0.5-0.7 s and the goals panel (0.3 s) stopped all steps every few seconds, in every career;
- the shim took a HUD label fading out under the crosshair for a screen fade and dropped the held keys (walking too, 1-2% of the play time).

To see live: Veyra lights the braziers and takes the amulet from the crux in Milchar.

**2026-12-30, `batch1_neutral_179` (incidents 178 and 181):** in Milchar, `carry 00018D96` (Ritual Torch) slipped 4 times and once was not held. The same carry worked in the labs with the newer play DLL. This game process (PID 19352) was started with the older one, which cannot hold a carried object long enough, and a session handover does not replace the DLL. Not a new fault. It can only be checked live after Veyra's game process has been started afresh. The early `loot` of the frozen Crux (`locked`, twice) followed a failed carry both times. Veyra has since left Milchar for another quest.

**2026-12-30, `batch1_neutral_181` (incident 186):** same cause. The game process (PID 19352, started 06:49) runs shim `1e02ffd17b10`, from before the carry fix. `carry 00018D96` slipped 6 times and was not held once, then the harness gave the torch up for the session. Even so, later plans asked for it 9 more times (`target_given_up`, 0 frames each), although the answer said "Drop it from your plan". That second part is AI-1002: the reason for a failure does not reach later plans.

**2026-12-30, `batch1_knight_180`: solved in a live career.** Urzara's game was started at 20:26 with the new play DLL (`e49ccd64`). The third `carry 00018D96` (turn 269) lit all three braziers in 850 frames, `loot 0001904B` gave the Amulet of Disintegration, and it was handed to Ahjazda.

The first two goes (turns 261 and 263, about 150 s each) failed for a fault of our own: at the second brazier the torch lay against something, 50 units from its place. She waited for it to come nearer before she turned, and it could only come free by a turn. She stood still for 500 steps (about two minutes) in each. Fix: what did not come nearer while she waited is turned off its obstacle.

Veyra (`batch1_neutral_189`, old DLL) still loses hold of the torch (`slipped` three times, `too_late` once).

## 2026-12-30, 21:45: the wait with a thing that lies against something (#329)

`batch1_knight_180` lit all three braziers live with the new play DLL, on the third carry. The first carries lost about five minutes: before a turn of more than 40 degrees the carrier waited for the torch to come back to its place, and it lay against a post. #329 turns such a thing free after one step of waiting.

- Unit test for the stuck spot: fails on the old code, passes on the new.
- Labs in real time: `lab_carry60` (77 steps) and `lab_carry61` (75 steps) with the change, `lab_carry62` (109 steps) without it. All lit three braziers at the first go; none met the stuck spot.
- `lab_carry59` slipped, but it ran without `--real-time`: the key goes up between two steps there. A carry lab needs `--real-time`.

Still needs the new play DLL, which a career gets only with a new game process.
