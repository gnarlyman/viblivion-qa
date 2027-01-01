# People whom a quest has taken out of the world are still searched for

**AI play issue.** Seen live: `batch1_knight_213` t76â€“91 and t176â€“217. Urzara looked for the trainer Marz in the chapel of Bravil about 20 times, and "arrived" each time at an empty spot.

## Cause

- Knights of the Nine (stage of `ND02`) switches the living Marz `0000A125` off and lays a body with the same name, `01001BDE`, in the chapel. Later the body is switched off too.
- The save marks both as off. `whereabouts` read these marks only of people who have moved. The body never moved.
- 123 people hang on a marker that is off when the game begins, and their own records do not say so. The search listed them all: Jak Silver, Khafiz, the household of Battlehorn Castle, the Golden Saints of later quests.

## Fix

- `whereabouts._place` reads the mark also of people who have not moved.
- New `play/switches.py`: where the save is silent, the marker they hang on decides.

## Checked

- 30 recent sessions of all six careers: 4,245 times "kept out", and none of them was seen in those sessions.
- Saves of two careers: Marz is gone in both. Castellan Athon is found for Urzara, who furnished Battlehorn Castle, and not for Mograsha, who did not.
- Loading it takes 1.2 s, once for each new version of the code.

Also found: for Urzara, Ohtesse is out of the world too. Nobody else can begin "Restoration Training" (conditions of its lines), so it is lost. The guide says so now.
