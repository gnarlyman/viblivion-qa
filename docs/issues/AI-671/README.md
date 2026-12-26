# AI-671: Swam against the rocks in the lava until she was dead

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_44`

In the plane behind the Bravil gate a Dremora pushed Shara off a walkway. She slid down the rocks into the lava. On its surface that hurts nobody ([AI-616](../AI-616/README.md)), but she never got out:

- Three tries in a row she swam against the same rock, 60 units beside a place where one can walk out.
- A walk to a door led her along a rock that leans over. It pushed her under again and again: 272 → 110 health.
- At another such rock she went on swimming forward for five seconds under the surface: 156 → 0.

The way to a shore was looked for by the height of the land alone. That does not know the rocks.

**Fix**, for every character and both drivers:

- The way out comes from the real shapes around her, the same map as in [AI-648](../AI-648/README.md): over the surface to where she can walk up, and on to a path. What stops her is avoided in the next try.
- Pushed under, she turns back at once to where she was afloat. Swimming up does not help below a rock.
- A walk that begins in the lava begins with the way out.

**Checked** on the game's shapes with a simulated swimmer, from the five spots where she was in there: out in 6 to 14 seconds of swimming each time. The search takes 0.2 s near a shore and 4 to 5 s when the next one is 3,000 units away. Not yet seen in the game.

**Looked at and left out:** a rule that refuses fight steps over an edge, by the same shapes. Replayed over 26 sessions it refused about 850 of 28,000 steps and caught 16 of 100 falls. Most falls are slides down a slope that begins harmlessly.

Tests: `tests/test_play_lava.py`.
