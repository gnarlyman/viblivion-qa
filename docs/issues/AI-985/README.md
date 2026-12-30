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
