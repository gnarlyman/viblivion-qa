# AI-548: She asked for the reward while Erthor was still behind the door

**AI Play / Companions** · fixed in code and tests, not yet seen in the game

`rt_shara_06` brought Erthor back from Bleak Flats Cave. He followed through the cave door, over the map and into the guild. At the door to the living
quarters he was 440 units behind, and came through 25 seconds after her. She had asked Adrienne by then: "I'll need to speak with Erthor
before I write it."

The game's own script agrees: Adrienne writes the recommendation once Erthor has reached her and they have talked.

Before she speaks to somebody, she now waits for those who went with her a moment ago and are not in the room yet, for up to 30 seconds since she
last saw them (`companions.wait_for`). Not with an enemy near.

Open: this gives them time to come in. Whether the two have finished talking is not known to the harness. If not, the next plan asks again.

Test: `test_she_lets_them_catch_up_before_she_speaks`.
