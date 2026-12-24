# AI-383: looking for people where they stood when the game began

**Status: FIXED on 2026-12-24, checked on three saves. Seen live, and made better: see the end.**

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

## What she sees herself is newer than the save

- **Seen:** `shara_after_006`, decisions 19 to 43. Jauffre asked her to come along and walked out of the chapel. `follow` ended
  with "lost", and the search named the place in the chapel where the last save had him. She went there twice.
- **Checked:** who vanishes beside a door has gone through it. In 60 sessions, 66 people vanished within 300 units of one and
  were seen again. 49 came back into the room, 16 were behind that door, and one was somewhere else.
- **Fix:** each step notes who leaves by which door.
  - The search names the place behind that door, and says that she saw them leave through it.
  - `follow` goes on through the door by itself.
  - News of someone who should be in sight and is not is left out.
  - A newer save knows better and replaces the note.
