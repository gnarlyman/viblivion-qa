# AI-690: Stood still for 200 seconds of a fight, over her carry limit

**AI Play / Fighting** · fixed in code and tests · found on 2026-12-26 in `rt_shara_46`

An undead drained Shara's Strength in a fight. Her carry limit fell from 420 to 370, and she carried 406. In a fight she puts spare weight down for that ([AI-504](../AI-504/README.md)), but it found nothing: her one heavy spare thing was a second Dwarven Cuirass, and things with the name of a worn one were left out. Right after the fight the ordinary `drop` freed her with that cuirass in four steps.

**Fix**, for every character: when the quick choice in a fight finds nothing, she drops what the ordinary `drop` would. She comes back for it, unless it would pin her again.

Not yet seen in the game.

Test: `tests/test_play_shed.py`.
