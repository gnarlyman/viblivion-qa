# AI-552: Fights and arrows still aim from the wrong eye height

**AI Play / Combat** · open

[AI-550](../AI-550/README.md) corrected the eye height for picking things up. Fights (`duel.py`), arrows and spells at a distance (`ranged.py`) and the melee aim in
`skills.py` still assume 110 units. For Shara that is 11.5 units too low, so she aims that much above where she means to. A person is tall enough for
that not to matter. A rat or a mudcrab may not be.

Left alone on purpose: the distances and angles of the fights were tuned with 110. First measure on recorded fights whether shots and blows at low creatures
miss more often, then change it.

Also open: the card for curing a disease always names the chapel in Chorrol, as the smith's card did.
