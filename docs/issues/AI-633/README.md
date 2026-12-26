# AI-633: She left the house by its balcony

**AI Play** · fixed, checked against the game data · seen in `rt_life_14`, decisions 243 to 250

Benirus Manor has a front door and a balcony door, and both lead to Anvil. Mazgra took the balcony door, which was nearer, and had to go back in and down the stairs.

**Fix, for every house:** a door is a balcony when the front door of the same house is below it and no path runs at its height. The way to the street no longer leads through it (`world._leave_balconies`). That is ten houses. The towers of Oblivion are left alone: bridges begin at their upper doors.

Test: `tests/test_play_world.py` (`test_nobody_leaves_a_house_by_its_balcony`).
