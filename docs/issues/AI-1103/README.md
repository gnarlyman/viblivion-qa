# A carried scroll could not be used outside of a fight

- **Domain:** Harness / AI play (`quest_uses.cast`), all characters
- **Seen:** `batch1_neutral_203` (Veyra), quest "Zero Visibility" stage 35, turns 434-456 (raw incident #359). Earlier: a Water Breathing scroll in `batch1_knight_198` (AI-1098, "Open").

## What happened
Veyra stood in Aleswell with Ancotar's ring on and the scroll "Reverse Invisibility" (`0003001B`) in the pack. `cast` knew only spells that a quest had given ("no open quest gave her a spell of that name"), and `wear` takes no scrolls. After seven plans the quest was put off.

## Fix
`cast` also takes a carried scroll by its name, when the game data says that it works on oneself (110 scrolls), or when its effect is a script, so that only its quest knows what it does (this one). Afterwards the own spell is chosen again. Scrolls that hurt others or need a target stay with the fight.
