# AI-422: She and her guide each waited for the other

**Status: FIXED on 2026-12-24 and seen live.**

## Seen

`onward_try_034`, decisions 146 to 165, The Path of Dawn. Baurus leads the way to the meeting in the sewers. In the Waterworks he stopped,
and two `follow` ended with "he stands still", 328 and 281 units behind him. She walked up to him, and he went on at once. That happened
three times (decisions 149, 151 and 152). Then she took him for stuck, looked for the Sunken Sewer by herself, came out of the sewers
in the city, and went back in to look for him.

## Cause

A guide of the game walks on only when the player is close behind him. `follow` keeps a gap of up to 360 units, so that it does not push
him, and it kept that gap when he stopped. So each of them waited. 17 of the 24 follows that ended this way in the three careers stopped
at 270 to 350 units.

## Fix

When the leader has stood for two seconds, she steps up to 150 units. If he goes on, she follows as before. If he still stands after four
seconds beside him, the follow ends and says so.

`skills._go_to`. Test: `tests/test_play_v3.py`.

## Seen live

`onward_try_035`, decisions 10 and 12: she followed Baurus for 4,042 and 1,217 units, up to his talk before the meeting in the sewers. A
rat ended the first walk. No follow ended with "he stands still".
