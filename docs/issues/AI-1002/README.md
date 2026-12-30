**Classification:** Harness / AI Play issue. Not a game bug.

## What happened (2026-12-30, 13:43 to 14:29)
Two characters went back to the same person again and again for something that could not work as things stood. Each trip cost several area changes.

- **`batch1_good_178` (Elara), Kithlan `000131C4`:** `Conspiracy` needs a disposition of 80. The game showed 50 to 58, and `disposition_if_paid` 59. Asked about it in at least six talks, with Charm (Beguiling Touch) in several, always "I don't know anything about a conspiracy".
- **`batch1_neutral_181` (Veyra), Una Armina `0001586E`, Museum of Oddities:** four visits with a "Watcher's Eye" (`0001B6AF`, an ordinary ingredient). The museum takes the *Blind* Watcher's Eye (`00043430`). The only answer offered was "Not right now.", which means that nothing in the pack counts.

## Cause as far as known
The harness sees the reason during the talk: the disposition it needs and has, or that declining is the only answer. The plans written later, away from that person, send the character back for the same thing. Not yet checked in code where that knowledge is dropped.

## Rule to build (one for all)
A visit that failed for a known reason is kept with that reason until it changes: disposition too low (needed, reached, best reachable by bribe and charm), or an item that is not in the pack (which ones count, from the dialogue conditions). The planner reads it next to the quest, as `play/quest_news.py` does for dead people and unbeatable foes (AI-1001).

Related: AI-917 (museum), AI-1001.

**A third case (incident 186, `batch1_neutral_181`):** `carry 00018D96` was planned 9 more times after it had been given up for the session, with trips back to Milchar in between. A target given up for the session belongs to the same rule: the planner has to read it next to the quest.
