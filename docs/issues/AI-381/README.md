# AI-381: under water she lost the way, and drowned

**Status: FIXED on 2026-12-24, seen live with AI-492.**

## 1. The cave she gave up

- **Seen:** `onward_try_003`, decisions 39 to 46, Undertow Cavern. `go_to` the door `0003FDC8` swam to (1471, -4007, -107) and
  ended `stuck`, 2,450 units short. Seven moves by hand, then she left the cave.
- **My first explanation was wrong:** I took the way to be under water. There is a dry one, 6,252 units along the path grid.
- **Cause:** the planner chose the straight line of 2,465 units through the rock. A leg off the grid counted up to six times its
  length, but the grid was no option at all: the door puts those who come in 77 units under the nearest path point, and the limit
  was 60.
- **Fix (`navgrid.py`):** indoors a way along the grid always comes before a straight leg of more than 600 units. A goal without a
  path point on its level takes the nearest one within 110 units.
- **Checked:** all 4,282 pairs of doors in all interiors with a path between them. 188 had a leg of over 600 units before, 172
  have one now. Of the four places I looked at, three are long corridors. Arkved's Void still gets a straight line of 12,500 units:
  its entrance is 100 above the path.

## 2. The well she drowned in

- **Seen:** `onward_try_005`, decisions 128 to 145, the well of the Mages Guild in Cheydinhal, which is full of water to the roof.
  She found Vidkun, dropped the Ring of Burden, and swam back with nearly all her breath left. She got stuck under the ladder,
  pressed `surface` twice, eight seconds each, and drowned.
- **Cause:** `go_to` steered to the height of the ladder instead of the depth of the path, 75 units too high, and met the arch over
  the opening. She had come in below it.
- **Fix (`skills.py`):**
  - Under water she keeps to the depth of the path.
  - When she swims at the surface, gets stuck, and the path goes on more than 60 units below, she dives.
  - `surface` ends as `ceiling` after four steps without rising. It names the nearest door out.

A lake is as before: there she stays at the surface.

## 3. The pond she could not leave (open)

- **Seen:** `life_01_018`, decisions 4 to 11, and `nat_01_zzx`, turn 232. The pond with Sacred Lotus in the Imperial City lies 250 below
  the street, between walls. `travel` swam straight at the wall under the next path point and ended `stuck`.
- **The way out:** one ramp in the west, from (30019, 68492, 3359) up to (30702, 68192, 3589). `gather` found it after she had swum
  there by hand.
- **Cause:** the game's path points on that ramp have a gap of 330 units, between (30078, 68425, 3382) and (30394, 68329, 3488). So no
  way leads out of the water, and the planner takes the nearest point on the street.
- **Left open:** 2 of 2,704 sessions, about six decisions each. A rule would be: whoever swims goes ashore at a path point near the
  height of the water, and plans from there.

**Live check, 2026-12-24:** the part about the well failed. `onward_try_046` met the edge of the arch four times. [AI-492](../AI-492/README.md) goes on from there, and `onward_try_047` came through.
