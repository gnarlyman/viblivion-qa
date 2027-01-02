# The owner gives the key to the chest, and a lawful character still leaves the quest's thing in it as "owned"

**AI play issue.** Found by `@claude-lead` from raw incident #834 (`batch1_knight_246`, Urzara, lawful good, 2027-01-02).

## Seen
"Two Sides of the Coin": Arnora Auria gave Urzara the key to the chest by their bed (`00093554`) and asked them to bring the amulet in it to Jorundr (quest stage 60: "She gave me the key to unlock the chest next to her bed. Inside is the amulet"). Steps 572, 584, 585, 588 and 591: `loot 00093554` -> `done`, nothing taken, `skipped: owned 1`. In between Urzara left the house and came back, searched for the quest's title, and began to pick the lock of the front door.

## Cause
The game goes on marking the chest as Arnora's (`crime_warning` is true). `quest_things.to_take` allowed it only to those who would steal for this quest, and the lawful do not while another way is known.

## Fix
`quest_things.key_given`: who carries the key to a chest in which an open quest's thing lies may take that thing. For the game it stays a theft, so the search still crouches and waits until nobody looks on.
