# AI-383: looking for people where they stood when the game began

**Status: FIXED on 2026-12-24, checked on three saves, live check open.**

- **Seen:** `shara_after_004`, decisions 9 to 18. After the siege she looked for Savlian Matius at his barricade, twice, and
  then at the dead gate. Eight of 28 decisions. `life_01_007` had looked for Vilena Donton in the same way.
- **Cause:** `survey` knew people only from the master file, where they stand when the game begins.
- **Fix (`play/whereabouts.py`):** the last save has the place of everybody the game has moved, also far away. A player sees that on
  the compass. While she prepares, a save is at most some eight decisions old. Reading it takes 20 ms.
  - The answer says how old the news is, whether the person is dead, and no longer lists whom the game has taken out.
  - 341 people start switched off until a quest brings them on. They were never in the search. Now they are, once they are there.
  - The game keeps no height for people who walk far away from her. They are put on the path nearest to them.

| Save | Person | Before | Now, and right |
|---|---|---|---|
| `shara_after_002_t00302` | Savlian Matius | Barricade | Chapel of Akatosh |
| | Brother Martin | Chapel of Akatosh | The camp road outdoors |
| | Glarthir, Antus Odiil | Nobody | Skingrad, west of Chorrol |
| `shara_after_004_t00060` | Rienna | Nobody | Desolate Mine |
| `life_01_009_t04392` | Vilena Donton | Fighters Guild | Third floor of her house |
