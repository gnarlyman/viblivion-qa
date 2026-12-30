**Class:** AI Play Issue (navigation). `batch1_neutral_178`, build 408, New Sheoth; also incidents 133 and 155.

## What happened
On the way to Thadon, Veyra went to and fro through the gate between Bliss and Crucible (turns 20335-20403). In each half the search said that the way leads through the other one. Later travel to the Palace Grounds failed for the same reason.

## Cause
A town in pieces and a plane of Oblivion were measured along their paths only while she stood in them. Seen from the other side of a door, the straight line counted: 3,630 units instead of 9,231 through Bliss. So the other half always looked shorter.

## Fix
Every place is measured along its paths, from wherever one looks at it (`play/nav/plan.py`). Of 908 ways through such lands, 10 turned back at the first door before and 7 after. New Sheoth is right on both sides, and the search is as fast as before.

## Left
The other 7 are two doors in planes of Oblivion (`0003E746` Spindle Shrine, `0001485A` The Fume Vaults) whose front is off the paths, on a way that is not certain anyway. A door off the paths can be used as a bridge to an unknown part of the plane.
