# The brake for a quest that does not move forgets what it counted

**Class:** Harness / QA issue (AI play). Seen with incident #807 (Eridor, `batch1_knight_245`, see AI-1241), and behind many long detours.

## What happens
A quest that does not move rests after 160 decisions (`play/quests/visits.py`, AI-1119). In the last 12 sessions of each career quests still took up to 1,600 decisions at one line of the journal ("The Antipodean Hammer", "Brithaur", "Independent Thievery"). Their count began anew up to 31 times, and the rests they had earned were lost.

## Causes
1. **Each load of a save:** the progress is kept as tuples and comes back from the save as lists. The comparison says "changed" every time.
2. **Progress of something else:** all ranks and all things still to get were compared. A Diamond for an errand reset "Brithaur", a rank in the Court of Madness reset "Seeking Your Roots".
3. **News of any quest** while indoors.
4. **Each new room**, without an end.

## Measured (last 16 sessions of the six careers)
| | |
|---|---|
| quest steps that went on | 412, of these 96 % within 240 decisions |
| decisions for quests in all | 42,122 |
| after the 320th for the same line, with no progress of its own | 8,783 (21 %) |
| lines that did move after that | 12 |

## Fix
- Only what the quest itself is about ends its count: its journal, ranks in a faction that it names, things that its entry names.
- Compared as the save gives it back.
- A new room begins the count anew only up to 320 decisions in all, and the earned rests stay.

Merged as #603 (`dc576993`) on 2027-01-02. To watch: does the planner leave a resting quest alone, and does a quest that needs more time come back.
