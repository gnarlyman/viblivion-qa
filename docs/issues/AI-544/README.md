# AI-544: "Cheydinhal Mages Guild" was not found

**AI Play / Navigation** · fixed in code and tests

The game calls the hall in Cheydinhal "Mages' Guild", the one in Skingrad "Skingrad Mages Guild" and the one in Chorrol "Fighters Guild". Shara
(`rt_shara_06`) asked for the "Cheydinhal Mages Guild" three times. From the castle she was shown its doors and guards, in the street
the well of the guild came first. Once inside, the step was still open, and she went out again to look for it.

Fixed: `World.in_town` finds the hall by town and name, whatever the game leaves out. Checked against the game's data: all eleven guild halls
from Anvil to Skingrad that were tried are found. A look-up shows the hall and the doors to it, `onward` walks there without a question, and
the step is done once she is inside. `situation-v1` uses the same look-up.

Test: `test_the_hall_of_a_town_goes_by_the_name_she_asked_for`, `test_a_hall_under_another_name_is_where_she_is`.
