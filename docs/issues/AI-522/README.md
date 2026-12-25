# AI-522: The hatch at the bottom of the shaft is out of reach

**AI Play / Navigation** · open

The door `000706AF` in the Test of Courage lies flat in the floor. Its middle is 103 beside its hinge. `go_to` measures the way, the
distance and the depth from the hinge and the landing in front of it, and only the look goes to the middle
([AI-494](../AI-494/README.md)).

`breath_lab_1` stopped 49 beside the hinge, 138 above it and 203 from the middle. The game reaches 150 from the eyes. Both tries ended
with `arrived_no_target`. `life_01_042` got through only after six moves by hand.

To do: for a door that lies in the floor or the ceiling, take the way, the distance and the depth from its middle.
