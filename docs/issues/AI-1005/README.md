**Classification:** Harness / AI Play issue. Not a game bug.

## What happened (2026-12-30, 16:35 to 16:46, `batch1_knight_171`, Urzara, lawful good)
"The Lady of Paranoia" stands at "Anya Herrick may know something about a conspiracy. I should find and interrogate her."
1. Urzara fetched Herdir, went to Anya with him, asked about "Conspiracy" (turn 406 or so), chose "Very well. You shall be spared." and sent Herdir back (turn 409).
2. That does not move the quest. The next plan took the step after next from the guide: listen above the alley to Ma'zaddha and Nelrene (stage 60). Their meeting is not on yet.
3. "The Lady of Paranoia" as a travel target gives nothing at this stage, "walkway" neither. Urzara listened twice in Crucible beside a Dark Seducer Guard, in full sight: "quiet".

## Causes
- **The plan runs ahead of the quest.** The planner sees the later steps of the guide and may do them, although the stage they need has not been reached.
- **The guide does not say that Anya talks only under torture.** In the game data her answer to "Conspiracy" at stage 40 offers torture or sparing her, and what she knows is in her greeting after the torture (`SE05PostTortureGreet`). No answer of hers opens at a higher disposition.
- **So a good character has no way on here**, and nothing tells the planner. `batch1_good` (Elara, chaotic good) avoids it as well and is heading for the same place.

## Open decision (user)
May a good character let Herdir question Anya when the main quest of the Shivering Isles has no other way?

## Rule to build
A guide step whose stage has not been reached is told as "later", and a plan step for it is refused with the step that comes first. Related: AI-1002.

## Decision (user, 2026-12-30)
Good characters may let Herdir question Anya when the story has no other way. They still look for a kinder one first. The guide entry now says so for this one step, and the moral compass follows the guide where it says that there is no other way.

## Second cause
The planner looked the whole entry up and planned the alley meeting (stage 60) while the quest stood at Anya (stage 40). Later steps are now told as "cannot happen before `now` is done", and lying in wait for a later meeting is refused with the step that comes first.

2026-12-30 17:18, `batch1_good_180` (Elara), live with #308: tried the kind way with Anya first, then let Herdir question Anya, heard who recruited Anya, and went on to Ma`zaddha. Verified live for this step. `batch1_knight` (Urzara) got the code at 17:19 (`batch1_knight_172`).
