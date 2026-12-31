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

## 2026-12-30: the next step, Ma'zaddha (PR #311, 82d71a3b)

batch1_good_180 got past Anya Herrick, then spared Ma'zaddha six times and left the quest alone.

From the dialogue data (all INFO, SCPT and QUST records): stage 55 is set only after Herdir has questioned Ma'zaddha, stage 60 only after Herdir has questioned Sickly Bernice (from 50), Bhisha, Caldana Monrius or Cutter (from 55). At stage 70 Ma'zaddha's line needs `MazaddhaTorture >= 1`. So the least is two: Ma'zaddha and one citizen, once each. Nelrene needs none: with the sword from Ma'zaddha's house (stage 100) they confess.

The guide says that now. Not tried in a game yet.

### 2026-12-30: seen live, and what is still open
- Ma'zaddha's and Caldana Monrius' steps worked in `batch1_good_181`; the quest ran to stage 130.
- After telling Syl, `survey "Torture Chamber"` found the quest's own spot (turn 134). The decision model then took the exit door instead (turn 135). That broke the scene (G-214). The guide says to stay since #313, not seen live yet.
- Muurine survived and now walks free in the House of Mania. An attack there hit Syl, a friend, and brought a bounty (turn 169). Whether a good character may kill the condemned Muurine is a question for the user. Until then the quest rests for Elara.
