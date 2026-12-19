# AI-24 A clipped menu row could leave a different birthsign selected

_Formerly H-213._

**Harness / QA Runner, menu perception and interaction. Fixed locally, build 135, game revision 5a9f1a0.**

In fresh `NG_full_03`, the birthsign list exposed The Warrior as option 13. The row existed in the tile tree but was below the visible list. Decision 114 requested it. Two clicks produced `no_change`. The driver still selected Done on decision 115 and accepted the next prompt on decision 116. The actual choice was **The Apprentice**. This was ordinary gameplay with an unintended choice. The live run kept that choice.

![A click below the list left The Apprentice selected](missed.png)

![Confirmation named The Apprentice](wrong.png)

The harness now recognizes the birthsign menu. For scrollable list panes it checks row centers against the displayed area. To reveal a clipped choice, drag the scrollbar thumb using normal mouse input. Read the list again and match the pane, list index and label before clicking. A changed menu, ambiguous identity or unchanged scroll position stops the attempt. The driver still chooses the row and confirms it.

## Isolated retest

Loaded verified checkpoint `NG_full_03_t01369` on three separate mock branches. Each used $0 in model calls and stopped at its turn limit. These probes provide no credit toward an autonomous completion.

* `NG_scroll_01` clicked the track and failed to move the list. The harness returned `outside_list`.
* `NG_scroll_02` dragged the thumb. Turn 9 selected the intended row and the game displayed The Warrior's ability.
* `NG_scroll_03` repeated the drag and selection, then clicked Done. The game asked for confirmation of **The Warrior**. Option 13 meant The Warrior before scrolling and Done afterward. Record the row identity alongside the action when evaluating reuse across runs.

![The Warrior after scrolling and clicking](selected.png)

![The game confirms the requested birthsign](confirmed.png)

Repeat the [fixed input list](select.json) with a free game slot on this host. Inspect the selected ability and confirmation text on decisions 9 and 10. The expected whole-game verdict is unverified.

```powershell
$env:VIBQA_SHIM_DLL='E:\ViblivionQA\shims\play_new_game\vib_sdl2_shim.dll'
.\.venv\Scripts\python.exe -m vibqa.cli play start --build-id 135 --goal new_game --from-node NG_full_03_t01369 --driver mock --mock-plan fixed_list --mock-file docs/issues/AI-24/select.json --max-turns 11 --recoveries 0
```

`tests/test_play_vision.py` checks an offscreen row, a successful reveal, a nonmoving scrollbar and a different label after scrolling.
