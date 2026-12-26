# AI-600: Back and forth between two doors of one room

**AI Play** · fixed · seen in `rt_life_10`, 678 to 712 s

After a fight in the shrine's antechamber Mazgra walked to one inner door, through it, to the next one 88 m away, back to the first and to the second again: 28 seconds, with nothing behind either of them.

**Cause:** a door may be taken twice before it leaves the list. That is right for a door to another place ("in and out, and in again"). A door inside a room leads nowhere, and with two of them there were four walks.

**Fix:** a door without a place behind it is offered once.

Test: `tests/test_rt_play_life.py` (`test_a_door_inside_a_room_is_offered_once`).
