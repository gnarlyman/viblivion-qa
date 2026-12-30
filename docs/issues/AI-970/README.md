# A search for a room without a name leads out of the building

**AI Play Issue.** `batch1_neutral_152`, decision 55, House of Dementia (`00012F53`). Found by agy while tracing G-214.

- Syl asks for a meeting in the "Torture Chamber". That room has no name in the game data, so the search found nothing and listed the exits. Veyra took the door to the Palace Grounds.
- Fix: such a search first lists where a quest of the log goes on inside this same building, then the exits.
