# AI-13 The driver kept moving with untreated injuries

_Formerly H-202._

**Harness / QA Shim and Runner. Fixed locally on build 135, game revision 5a9f1a0.**

`NG_guide_04` tapped Cast after taking damage. On turns 58 and 65 neither HP nor magicka changed. Turn 69 restored 8 HP. By the last decision the character had 34 of 80 HP and 78 magicka. Counting key presses as treatment would give the wrong result.

`NG_care_probe02` started at `NG_guide_04_t00366`. The second cast, sent just after the first health increase, did nothing. In the isolated retest `NG_care_probe03`, allowing another second for recovery produced 64 → 72 → 80. Both probes are assisted.

The same two gains occurred on autonomous `NG_reference_01` turn 3. Turn 11 used a Weak Potion of Healing for 65 → 80. On turn 26 four casts gave 35 → 43 → 51 → 59 → 67, then the low magicka tutorial opened. Read the individual uses under `care` in the event journal. A later skill increase changed the displayed casting cost from 19 to 18.

![Second heal in the autonomous run](heal.png)
![Interruption after four casts](low.png)

Use effect records from the master file, current spell selection and live inventory. Resolve identical display names by ID where available. Heal Minor Wounds has both 8 and 10 point forms. The character knew 00000136, the 8 point variant. Never use an unknown, mixed, harmful or other-target spell automatically. Learn the actual cost from the menu. Stop for approaching threats, no health gain, menus, insufficient magicka, a running timed heal or the cast bound. One heal can use a potion and up to eight casts.

`NG_effects_01` was an independent manual test. No effects were active initially. After using an existing Chameleon scroll, the active list showed CHML, magnitude 25, duration 30 s. Two requests three seconds of game time apart returned 28.47 then 25.45 s remaining. The queries themselves advanced zero frames. Missing or partial reads are distinguished from a confirmed empty list.

![Chameleon effect after casting](timed.png)

Tests include `test_play_care.py`, `test_play_magic.py`, `test_play_belongings.py` and `test_play_belongings_symbols.py`. The control for a failed cast makes no health change. A timed heal prevents a redundant cast, a different active effect does not.
