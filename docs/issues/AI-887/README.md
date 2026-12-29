# {ID}: The quest hint leads back to a person who already follows

**Domain:** AI Play / Quests. Not a game bug. Found in the review of the planner's reports on 2026-12-28.

The log says: "I am to meet Oreyn at the Fighters Guild in Leyawiin. From there, we will travel to Arpenia". Oreyn says: "We need to check out Arpenia. Come on. I'll follow you." The hint keeps saying "It points at a spot now (Fighter's Guild). travel with query Azani Blackheart goes to that spot."

- `batch1_good_098`, decisions 245 to 251: led out of Arpenia, and back in.
- `batch1_good_100`, decisions 193 to 211: led out of Arpenia, by map to Leyawiin, to the guild, Oreyn says it again, back to Arpenia. 18 decisions.

Next: when the quest's person follows, their place is no goal any more; the hint should name the next place in the entry.
